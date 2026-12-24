#!/usr/bin/env bash
# Deixa a IA atendendo em http://127.0.0.1:8080, sem chave: baixa (se ainda não houver) o programa llama.cpp e um
# modelo aberto, confere os dois e espera o servidor responder. As versões são fixas para a edição de amanhã não
# mudar sozinha. Para trocar o modelo, mude o endereço e o SHA-256 aqui e o DEFAULT_MODEL em pipeline/adaptation.py.
set -euo pipefail

PASTA=ia
REGISTRO="${IA_REGISTRO:-/tmp/ia.log}"

LLAMA_VERSAO=b13638
declare -A LLAMA_SHA256=(
  [arm64]=1dac5aace75d467695e7ce18b34a3e49c1b9fe6c2900bff3f03841aefdc7098a
  [x64]=62c807f09f4450e346cbd288115e13950ff49f4ff8ad6bf86650ed4eb7aa09e4
)
# Gemma 4 26B, do Google, licença Apache 2.0, na versão compacta da Unsloth (12,7 GB). Entre os que cabem nos 16 GB da
# máquina, é o que escreve e confere melhor (ver a DEC-008).
MODELO=https://huggingface.co/unsloth/gemma-4-26B-A4B-it-GGUF/resolve/c099eb48e663fd284577b04978a94ffccb261841/gemma-4-26B-A4B-it-UD-Q3_K_M.gguf
MODELO_SHA256=811882f6df81c8ea204a5d382f196d6bd601245091786912d4c70df41cdfa052

baixar() { # endereço, arquivo, sha256
  if [ -f "$2" ] && echo "$3  $2" | sha256sum --check --status; then
    echo "Já estava aqui: $2"
    return
  fi
  echo "Baixando $2"
  curl --fail --location --silent --show-error --retry 5 --retry-all-errors --retry-delay 20 --output "$2.parcial" "$1"
  echo "$3  $2.parcial" | sha256sum --check --quiet
  mv "$2.parcial" "$2"
}

case "$(uname -m)" in
  aarch64 | arm64) maquina=arm64 ;;
  *) maquina=x64 ;;
esac
programa="llama-$LLAMA_VERSAO-bin-ubuntu-$maquina.tar.gz"

mkdir -p "$PASTA/llama"
baixar "https://github.com/ggml-org/llama.cpp/releases/download/$LLAMA_VERSAO/$programa" "$PASTA/$programa" "${LLAMA_SHA256[$maquina]}"
baixar "$MODELO" "$PASTA/modelo.gguf" "$MODELO_SHA256"
tar --extract --gzip --file "$PASTA/$programa" --directory "$PASTA/llama" --strip-components=1

# swa-full: sem isso o servidor relê as notícias curtas a cada pedido, e cada conferência leva 40 segundos em vez de 4
# cache-ram 0: sem isso ele guarda pedidos antigos na memória até ela acabar
LD_LIBRARY_PATH="$PASTA/llama" nohup "$PASTA/llama/llama-server" \
  --model "$PASTA/modelo.gguf" --host 127.0.0.1 --port 8080 \
  --ctx-size 5120 --swa-full --parallel 1 --cache-ram 0 --threads "$(nproc)" > "$REGISTRO" 2>&1 &
servidor=$!

for _ in $(seq 1 150); do
  if curl --silent --fail http://127.0.0.1:8080/health > /dev/null; then
    echo "IA pronta."
    exit 0
  fi
  if ! kill -0 "$servidor" 2> /dev/null; then break; fi
  sleep 2
done
echo "A IA não ligou. Últimas linhas do registro:"
tail -n 40 "$REGISTRO"
exit 1
