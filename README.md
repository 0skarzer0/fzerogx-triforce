# F-Zero GX en Sega Triforce

Scripts para convertir el F-Zero GX de GameCube (PAL v1.01) en una imagen que se carga por red en la DIMM de una
**Sega Triforce Type 1** (NetDIMM + Raspberry Pi con WiPi). Forma parte de
[triforce-crazytaxi](https://github.com/0skarzer0/triforce-crazytaxi).

No incluye el juego, ni SegaBoot, ni ninguna imagen: cada cual pone la suya.

## Estado
| Dónde | Resultado |
|---|---|
| Dolphin (modo Triforce) | Arranca, carga sonido y llega a la pantalla de la tarjeta de memoria |
| Placa real | Pendiente de probar la versión con las claves capturadas y el vídeo a 480p |

Falta: mando (el juego pide A; en Triforce el puerto 1 es la placa base JVS) y quitar la tarjeta de memoria.

## Qué hace
1. `build_triforce_image.py`: imagen compacta (< 496 MB, lo que cabe antes de las zonas especiales de la DIMM de
   512 MB). Vídeos y músicas largas apuntan a un fichero ya presente (alias en el FST). Añade `boot.id`.
2. `patch_dicmd.py` (lo llama el anterior): los juegos de Triforce cifran los comandos del lector (DICMDBUF0-2):
   opcode en el byte bajo de CMDBUF0, semilla en los 16 altos y XOR con tres claves. Cada `stw rS,0x1C(rDI)` del
   juego salta a una rutina que cifra con semilla 1 (las claves no cambian). Seek (0xAB) se cambia por Inquiry (0x12),
   porque 0xAB es Execute en la media board.
3. `tf_type1.py`: apploader y `boot.id` de Type 1 copiados de una imagen Triforce Type 1 propia. Con el apploader de
   GameCube la placa se queda en "Now loading" y se reinicia.
4. `tf_fzgx_hw.py`: ajustes para la placa real:
   - SegaBoot deja en 0x80000000/4/8 la clave del próximo comando. Una entrada nueva la copia a 0x80002600 antes de
     que el juego toque esa zona (la placa entra en **modo real**: direcciones físicas; y se vuelca la caché con
     `dcbf`). Las rutinas de cifrado leen de ahí.
   - Todos los modos de vídeo del juego pasan a ser su 480p: el monitor es de 31 kHz (DIP 6 de la placa base en ON).

## Uso
```sh
sh construir.sh "F-Zero GX (E) (v1.01).gcm" fzgx-triforce.bin mi_juego_type1.bin
```
Necesita [cdmn1/triforce-ikrg](https://github.com/cdmn1/triforce-ikrg) (`package_triforce_netboot.py`) en
`TRIFORCE_IKRG` o en `../triforce-ikrg`. Envío: `netdimm_send IP fzgx-triforce.bin.gz` desde la Pi.

## Agradecimientos
- [cdmn1/triforce-ikrg](https://github.com/cdmn1/triforce-ikrg): empaquetado netboot de Triforce.
- [Dolphin](https://github.com/dolphin-emu/dolphin): su emulación de la media board y la placa base es la referencia
  del cifrado de comandos.
