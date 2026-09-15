# Guía de Downgrade Samsung Galaxy A52 5G (SM-A526B) en Linux

Esta guía documenta el proceso para revertir una actualización de software que rompió el táctil debido a una pantalla no original.

## 1. Identificación Técnica (Punto Crítico)
Antes de descargar nada, necesitamos el **Número de Binario**.
* **Cómo obtenerlo:**
  * Conecta un mouse OTG y ve a `Configuración > Acerca del teléfono > Información de software > Número de compilación`.
  * O entra a Modo Recovery (con el móvil apagado, Vol Up + Power mientras está conectado por USB a una PC) y lee la línea que dice algo como `RP SWREV: B:X K:X S:X`. El número después de la **B** es el binario.

**Regla:** Solo puedes instalar un firmware con el mismo número de binario o superior al que tienes actualmente.

## 2. Herramientas en CachyOS/Arch
Instala las herramientas necesarias para descargar y flashear:

```bash
# Para descargar firmware (samloader)
paru -S samloader

# Para flashear (Heimdall es la alternativa a Odin en Linux)
paru -S heimdall
```

## 3. Descarga de Firmware (Ejemplo)
Si tu modelo es SM-A526B y tu región es ARO (Argentina), usa samloader para buscar la versión anterior con el mismo binario.

```bash
# Buscar versiones disponibles
samloader -m SM-A526B -r ARO checkupdate

# Descargar (reemplaza por la versión deseada)
samloader -m SM-A526B -r ARO download -v [VERSION] -o ./firmware/
samloader -m SM-A526B -r ARO decrypt -v [VERSION] -i ./firmware/[ARCHIVO_ENC] -o ./firmware/firmware.zip
```

## 4. Flasheo (Advertencia)
Heimdall en Linux puede ser inestable con modelos nuevos. Si falla, se recomienda usar **Odin v3.14.4** en una PC con Windows nativo.

**Si usas Heimdall:**
1. Descomprimir el firmware.
2. Extraer el archivo PIT del archivo CSC.
3. Cargar las particiones manualmente (es un proceso avanzado).

**Si usas Odin (Recomendado):**
* `BL` -> Archivo BL_...
* `AP` -> Archivo AP_...
* `CP` -> Archivo CP_...
* `CSC` -> Archivo CSC_... (¡No use HOME_CSC!)

## 5. Bloqueo de Actualizaciones Post-Downgrade
Una vez que el táctil funcione, conecta el móvil por USB y ejecuta estos comandos desde la terminal para matar el proceso de actualización:

```bash
# Deshabilitar actualizaciones via ADB
adb shell pm disable-user --user 0 com.sec.android.soagent
adb shell pm disable-user --user 0 com.wssyncmldm
adb shell pm disable-user --user 0 com.sec.android.systemupdate
```

---
**Nota Ponytail:** No intentes downgrade si el binario subió y no hay firmwares viejos con ese binario. Es perder el tiempo. En ese caso, la única solución es hardware (pantalla original) o reprogramar el touch IC.
