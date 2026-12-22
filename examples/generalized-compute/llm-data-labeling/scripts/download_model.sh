#!/usr/bin/env bash
# Download model weights into models/<name>/, one folder per model, so several can sit side by
# side. The Dockerfile's MODEL line chooses which folder (if any) is baked into the image.
#
#   scripts/download_model.sh qwen             # Qwen3-4B-Instruct-2507   (Apache 2.0)
#   scripts/download_model.sh medgemma         # MedGemma 27B, text only  (HAI-DEF terms, see below)
#   scripts/download_model.sh both             # both of the above
#   scripts/download_model.sh qwen-small       # Qwen3-0.6B, for quick local tests
#   scripts/download_model.sh medgemma-small   # MedGemma 1.5 4B, for local tests
#   scripts/download_model.sh <org>/<repo>     # any other Hugging Face model
#
# MedGemma is gated: before downloading it, accept Google's Health AI Developer Foundations
# terms on its Hugging Face page while logged in, then run `hf auth login` here.
#
# Requires the `hf` command: pip install huggingface_hub (or pipx install huggingface_hub)
set -euo pipefail
cd "$(dirname "$0")/.."

usage() {
  sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//'
  exit 1
}

case "${1:-}" in
  qwen)           repos=(Qwen/Qwen3-4B-Instruct-2507) ;;
  medgemma)       repos=(google/medgemma-27b-text-it) ;;
  both)           repos=(Qwen/Qwen3-4B-Instruct-2507 google/medgemma-27b-text-it) ;;
  qwen-small)     repos=(Qwen/Qwen3-0.6B) ;;
  medgemma-small) repos=(google/medgemma-1.5-4b-it) ;;
  */*)            repos=("$1") ;;
  *)              usage ;;
esac

# Text that the HAI-DEF terms require to accompany any copy of MedGemma that is shared with
# another organization (section 3.1). Saving it inside the model folder means it travels with
# the weights wherever they go: into the image, a runtime-files bucket or a dataset.
HAIDEF_NOTICE="HAI-DEF is provided under and subject to the Health AI Developer Foundations Terms of Use found at https://developers.google.com/health-ai-developer-foundations/terms"

for repo in "${repos[@]}"; do
  name="${repo##*/}"
  dest="models/$name"
  if [ -d "$dest" ] && [ -n "$(ls -A "$dest")" ]; then
    echo "$dest already exists; skipping. Delete it first to download it again."
    continue
  fi
  echo "Downloading $repo into $dest ..."
  if ! hf download "$repo" --local-dir "$dest" --exclude "*.md" --exclude ".gitattributes"; then
    if [[ "$repo" == google/medgemma* ]]; then
      cat >&2 <<EOF

Could not download $repo. MedGemma is gated. To get access:
  1. Log in at https://huggingface.co and open https://huggingface.co/$repo
  2. Accept the Health AI Developer Foundations terms on that page
  3. Run: hf auth login   (with a token from https://huggingface.co/settings/tokens)
Then run this script again.
EOF
    fi
    exit 1
  fi
  if [[ "$repo" == google/medgemma* ]]; then
    echo "$HAIDEF_NOTICE" > "$dest/NOTICE"
  fi
  echo "Downloaded $repo into $dest ($(du -sh "$dest" | cut -f1))"
  echo "To bake it into the image, set MODEL=$name at the top of the Dockerfile."
done
