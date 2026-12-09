#!/bin/bash
# devcontainer の外向きの通信を、許可した宛先だけに絞る(docs/detailed-design/devcontainer.md 3章)。
# 起動のたびに postStartCommand から root で動く。最初に通信を閉じてから許可を足すため、
# 途中で失敗しても通信は閉じたままになる。何度実行しても同じ結果になる。
# CDN 等で IP が変わって届かなくなったときは、`sudo /usr/local/bin/init-firewall.sh` を実行し直す。
set -euo pipefail
IFS=$'\n\t'

# 名前で許可する宛先。GitHub は、公開されている IP の範囲(api.github.com/meta)で別に許可する。
ALLOWED_DOMAINS=(
  "api.anthropic.com"              # Claude Code
  "registry.npmjs.org"             # Claude Code の配布元
  "marketplace.visualstudio.com"   # VS Code の拡張機能
  "vscode.blob.core.windows.net"
  "update.code.visualstudio.com"
  "releases.hashicorp.com"         # Terraform のプロバイダー
  "registry.terraform.io"
  "pypi.org"                       # Checkov・pre-commit のハッシュ付きのロック(PR-7)
  "files.pythonhosted.org"
)

add_resolved() {
  local domain="$1" ips ip
  ips=$(dig +noall +answer A "$domain" | awk '$4 == "A" {print $5}')
  if [ -z "$ips" ]; then
    echo "ERROR: $domain の名前を引けない" >&2
    exit 1
  fi
  while read -r ip; do
    if [[ ! "$ip" =~ ^[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}$ ]]; then
      echo "ERROR: $domain の IP の形が正しくない: $ip" >&2
      exit 1
    fi
    ipset add -exist allowed-domains "$ip"
  done < <(echo "$ips")
}

# Docker の内部の DNS の規則を、消す前に控える
DOCKER_DNS_RULES=$(iptables-save -t nat | grep "127\.0\.0\.11" || true)

# 1. まず閉じる。以降で失敗しても、外向きの通信は閉じたままになる。
iptables -P INPUT DROP
iptables -P FORWARD DROP
iptables -P OUTPUT DROP
iptables -F
iptables -X
iptables -t nat -F
iptables -t nat -X
iptables -t mangle -F
iptables -t mangle -X

# IPv6 は使わないため止める(ip6tables が使えない環境では止まらない。devcontainer.md 6章)
if command -v ip6tables >/dev/null 2>&1; then
  ip6tables -P INPUT DROP || true
  ip6tables -P FORWARD DROP || true
  ip6tables -P OUTPUT DROP || true
  ip6tables -F || true
  ip6tables -A INPUT -i lo -j ACCEPT || true
  ip6tables -A OUTPUT -o lo -j ACCEPT || true
fi

if [ -n "$DOCKER_DNS_RULES" ]; then
  iptables -t nat -N DOCKER_OUTPUT 2>/dev/null || true
  iptables -t nat -N DOCKER_POSTROUTING 2>/dev/null || true
  echo "$DOCKER_DNS_RULES" | xargs -L 1 iptables -t nat
fi

# 2. localhost、DNS、確立済みの通信、ホスト(Docker Desktop)のゲートウェイ
iptables -A INPUT -i lo -j ACCEPT
iptables -A OUTPUT -o lo -j ACCEPT
iptables -A OUTPUT -p udp --dport 53 -j ACCEPT
iptables -A INPUT -p udp --sport 53 -j ACCEPT
iptables -A INPUT -m state --state ESTABLISHED,RELATED -j ACCEPT
iptables -A OUTPUT -m state --state ESTABLISHED,RELATED -j ACCEPT
HOST_IP=$(ip route | awk '/^default/ {print $3; exit}')
if [ -z "$HOST_IP" ]; then
  echo "ERROR: ホストのゲートウェイの IP を見つけられない" >&2
  exit 1
fi
iptables -A INPUT -s "$HOST_IP" -j ACCEPT
iptables -A OUTPUT -d "$HOST_IP" -j ACCEPT

# 3. 許可する宛先(TCP 443 だけ)。api.github.com を先に入れ、IP の範囲の一覧を取得できるようにする。
ipset destroy allowed-domains 2>/dev/null || true
ipset create allowed-domains hash:net
iptables -A OUTPUT -p tcp --dport 443 -m set --match-set allowed-domains dst -j ACCEPT
add_resolved "api.github.com"

echo "GitHub の IP の範囲を取得する"
gh_ranges=$(curl -fsS --proto '=https' --connect-timeout 10 https://api.github.com/meta)
if ! echo "$gh_ranges" | jq -e '.web and .api and .git' >/dev/null; then
  echo "ERROR: GitHub の IP の範囲を取得できない" >&2
  exit 1
fi
while read -r cidr; do
  if [[ ! "$cidr" =~ ^[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}/[0-9]{1,2}$ ]]; then
    echo "ERROR: GitHub の IP の範囲の形が正しくない: $cidr" >&2
    exit 1
  fi
  ipset add -exist allowed-domains "$cidr"
done < <(echo "$gh_ranges" | jq -r '(.web + .api + .git)[]' | grep -v ':' | aggregate -q)

for domain in "${ALLOWED_DOMAINS[@]}"; do
  add_resolved "$domain"
done

iptables -A OUTPUT -j REJECT --reject-with icmp-admin-prohibited

echo "通信の制限を確かめる"
if curl -s --connect-timeout 5 https://example.com >/dev/null 2>&1; then
  echo "ERROR: 許可していない宛先(example.com)に届いた" >&2
  exit 1
fi
if ! curl -s --connect-timeout 5 https://api.github.com/zen >/dev/null 2>&1; then
  echo "ERROR: GitHub(api.github.com)に届かない" >&2
  exit 1
fi
echo "通信の制限を設定した"
