#!/bin/sh
# Construye la imagen de F-Zero GX para la DIMM de una Triforce Type 1 (placa real).
# Uso: sh construir.sh "F-Zero GX (E) (v1.01).gcm" fzgx-triforce.bin [imagen_type1_de_referencia.bin]
#   - necesita cdmn1/triforce-ikrg (package_triforce_netboot.py) en TRIFORCE_IKRG o en ../triforce-ikrg
#   - la referencia es una imagen Triforce Type 1 propia (de ahí se copia el apploader)
set -e
D=$(cd "$(dirname "$0")/tools" && pwd)
export PYTHONPATH="$D:${TRIFORCE_IKRG:-$D/../../triforce-ikrg}"
python "$D/build_triforce_image.py" "$1" "$2" \
  --sites 0x80016cc0,0x800170a8,0x80017180,0x80017200,0x8001728c,0x80017334,0x800173cc,0x80017450,0x800174e8 \
  --alias "/movie/*.sfd=/movie/story06B.sfd" \
  --alias "/snd/char_bgm/*=/snd/char_bgm/draq_t.adx" \
  --alias "/snd/adx_bgm/story*=/snd/adx_bgm/mutecity.adx" \
  --alias "/snd/adx_bgm/roll.adx=/snd/adx_bgm/mutecity.adx"
python -I "$D/tf_type1.py" "$2" ${3:+"$3"}
python -I "$D/tf_fzgx_hw.py" "$2"
gzip -1 -k "$2"    # netdimm_send quiere la imagen en .bin.gz
