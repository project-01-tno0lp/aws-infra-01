# aws-infra-01(チーム1)の Claude Code 用の devcontainer(要件定義書 NFR-SEC-008・NFR-SEC-013、基本設計書 5.4.1・5.8.2)。
# ビルドの文脈はリポジトリの最上位(devcontainer.json の build.context)。scripts/ci/install-tools.sh を CI と共用する。
# 版を上げるときは docs/detailed-design/devcontainer.md の手順に従う。

# Docker の公式イメージの node:24-bookworm-slim(複数のプラットフォームをまとめた index のダイジェスト)
FROM node:24-bookworm-slim@sha256:f3690d9da7fcdea20facb2f14f08cbd0f6e442164d8b4bae44f11e850597b48f

ARG TZ=Asia/Tokyo
ENV TZ="$TZ"

# Debian のパッケージは、Debian のアーカイブの署名で確かめられる。
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates curl git gnupg less procps sudo unzip zsh jq \
    iptables ipset iproute2 dnsutils aggregate \
    python3 python3-venv \
  && apt-get clean && rm -rf /var/lib/apt/lists/*

# 検査ツール(gh・tflint・gitleaks・actionlint・zizmor)。版と SHA-256 は install-tools.sh の表で CI と共用する。
COPY scripts/ci/install-tools.sh /tmp/install-tools.sh
RUN bash /tmp/install-tools.sh /usr/local/bin gh tflint gitleaks actionlint zizmor && rm /tmp/install-tools.sh

# Checkov・pre-commit。ハッシュ付きのロックファイルから、ツールごとの venv に入れる(install-python-tools.sh を CI と共用する)。
COPY scripts/ci/install-python-tools.sh /tmp/python-tools/install-python-tools.sh
COPY scripts/ci/requirements/ /tmp/python-tools/requirements/
RUN bash /tmp/python-tools/install-python-tools.sh /opt/python-tools /usr/local/bin checkov pre-commit \
  && rm -rf /tmp/python-tools

# Terraform。チェックサムの一覧の署名が、指紋を固定した HashiCorp の鍵によるものであることを確かめ、一覧でファイルを照合する。
# (VALIDSIG の行の最後の値は、署名した鍵の主鍵の指紋)
# 指紋は HashiCorp の文書「Verify HashiCorp binary」の値。
ARG TERRAFORM_VERSION=1.17.2
ARG HASHICORP_PGP_FINGERPRINT=C874011F0AB405110D02105534365D9472D7468F
RUN set -eu; work="$(mktemp -d)"; cd "$work"; export GNUPGHOME="$work/gnupg"; mkdir -m 700 "$GNUPGHOME"; \
  base="https://releases.hashicorp.com/terraform/${TERRAFORM_VERSION}"; \
  curl -fsSL --proto '=https' -o key.asc https://www.hashicorp.com/.well-known/pgp-key.txt; \
  gpg --quiet --import key.asc; \
  curl -fsSL --proto '=https' -O "$base/terraform_${TERRAFORM_VERSION}_SHA256SUMS"; \
  curl -fsSL --proto '=https' -O "$base/terraform_${TERRAFORM_VERSION}_SHA256SUMS.sig"; \
  curl -fsSL --proto '=https' -O "$base/terraform_${TERRAFORM_VERSION}_linux_amd64.zip"; \
  gpg --status-fd 1 --verify "terraform_${TERRAFORM_VERSION}_SHA256SUMS.sig" "terraform_${TERRAFORM_VERSION}_SHA256SUMS" 2>/dev/null \
    | grep -Eq "^\[GNUPG:\] VALIDSIG .* ${HASHICORP_PGP_FINGERPRINT}\$"; \
  grep " terraform_${TERRAFORM_VERSION}_linux_amd64.zip\$" "terraform_${TERRAFORM_VERSION}_SHA256SUMS" | sha256sum --check --quiet; \
  unzip -q "terraform_${TERRAFORM_VERSION}_linux_amd64.zip" terraform; \
  install -m 0755 terraform /usr/local/bin/terraform; \
  cd /; rm -rf "$work"

# AWS CLI v2。配布物の署名が、指紋を固定した AWS の鍵(aws/aws-cli の scripts/install-v2/install.sh から写した公開鍵)によるものであることを確かめる。
ARG AWS_CLI_VERSION=2.43.1
ARG AWS_CLI_PGP_FINGERPRINT=FB5DB77FD5C118B80511ADA8A6310ACC4672475C
COPY .devcontainer/aws-cli-public-key.asc /tmp/aws-cli-public-key.asc
RUN set -eu; work="$(mktemp -d)"; cd "$work"; export GNUPGHOME="$work/gnupg"; mkdir -m 700 "$GNUPGHOME"; \
  gpg --quiet --import /tmp/aws-cli-public-key.asc; \
  curl -fsSL --proto '=https' -o awscliv2.zip "https://awscli.amazonaws.com/awscli-exe-linux-x86_64-${AWS_CLI_VERSION}.zip"; \
  curl -fsSL --proto '=https' -o awscliv2.sig "https://awscli.amazonaws.com/awscli-exe-linux-x86_64-${AWS_CLI_VERSION}.zip.sig"; \
  gpg --status-fd 1 --verify awscliv2.sig awscliv2.zip 2>/dev/null \
    | grep -Eq "^\[GNUPG:\] VALIDSIG .* ${AWS_CLI_PGP_FINGERPRINT}\$"; \
  unzip -q awscliv2.zip; ./aws/install --bin-dir /usr/local/bin --install-dir /usr/local/aws-cli; \
  cd /; rm -rf "$work" /tmp/aws-cli-public-key.asc

# Claude Code。版を固定し、自動更新を止める(devcontainer.json の containerEnv)。
ARG CLAUDE_CODE_VERSION=2.1.334
ENV NPM_CONFIG_PREFIX=/usr/local/share/npm-global
ENV PATH=$PATH:/usr/local/share/npm-global/bin
RUN mkdir -p /usr/local/share/npm-global && chown -R node:node /usr/local/share/npm-global
USER node
RUN npm install -g "@anthropic-ai/claude-code@${CLAUDE_CODE_VERSION}"

# tflint のプラグイン(版は .tflint.hcl)。署名の確認で sigstore に通信するため、通信の制限が掛かる前のビルドの時に入れる。
COPY --chown=node:node .tflint.hcl /tmp/tflint/.tflint.hcl
# CI は、GitHub の API の認証なしの回数の制限を避けるため、トークンを secret で渡す。secret のマウントは層と履歴に残らない。
# 運用者の PC ではトークンを渡さない(運用者の認証情報をビルドに渡さないため)。ファイルがない、または空のときは認証なしで取る。
# uid=1000 は node。secret の既定の所有は root で、node の RUN からは読めないため。
# 読む文を分けるのは、読めないときに set -e で止めるため(代入を前に置いたコマンドでは、読めなくても空のまま進む)。
RUN --mount=type=secret,id=github_token,required=false,uid=1000 \
    set -eu; \
    if [ -s /run/secrets/github_token ]; then \
      token="$(cat /run/secrets/github_token)"; \
      GITHUB_TOKEN="$token" tflint --init --config /tmp/tflint/.tflint.hcl; \
    else \
      tflint --init --config /tmp/tflint/.tflint.hcl; \
    fi; \
    rm -rf /tmp/tflint
USER root

# 名前付きのボリュームの置き場所を、node の所有で作っておく(ボリュームは初回にこの所有を引き継ぐ)。
RUN mkdir -p /commandhistory /workspace /home/node/.claude /home/node/.config/gh /home/node/.config/git /home/node/.aws \
  && touch /commandhistory/.zsh_history \
  && chown -R node:node /commandhistory /workspace /home/node/.claude /home/node/.config /home/node/.aws
COPY --chown=node:node .devcontainer/zshrc /home/node/.zshrc

# 通信の制限。node は、このスクリプトだけを sudo で実行できる。
COPY .devcontainer/init-firewall.sh /usr/local/bin/init-firewall.sh
RUN chmod 0755 /usr/local/bin/init-firewall.sh \
  && echo "node ALL=(root) NOPASSWD: /usr/local/bin/init-firewall.sh" > /etc/sudoers.d/node-firewall \
  && chmod 0440 /etc/sudoers.d/node-firewall

# イメージに入っている C.UTF-8 を使う(en_US.UTF-8 は入っておらず、日本語がバイト列で表示される)。
ENV LANG=C.UTF-8 LC_ALL=C.UTF-8
ENV DEVCONTAINER=true
ENV SHELL=/bin/zsh
WORKDIR /workspace
USER node
