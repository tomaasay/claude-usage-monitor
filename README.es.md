# Claude Usage Monitor

![Plataforma](https://img.shields.io/badge/plataforma-Windows-0078D4)
![Python](https://img.shields.io/badge/python-3.10%2B-3776AB)

Aplicación de bandeja para Windows que monitorea el estado y el consumo de tokens de **Claude Code** en tiempo real.

Muestra si Claude Code está inactivo, conectado o generando, y combina datos de logs locales con el endpoint oficial de uso OAuth de Claude.

## Tabla de contenidos

- [Funciones](#funciones)
- [Indicadores de estado](#indicadores-de-estado)
- [Requisitos](#requisitos)
- [Inicio Rápido](#inicio-rápido)
- [Hooks de Claude Code](#hooks-de-claude-code)
- [Uso Oficial](#uso-oficial)
- [Configuración](#configuración)
- [Artefactos de build](#artefactos-de-build)
- [Privacidad](#privacidad)
- [Arquitectura](#arquitectura)
- [Fuentes de datos](#fuentes-de-datos)

## Funciones

- Icono de bandeja con estado en vivo de Claude Code.
- Detección en tiempo real mediante hooks de Claude y respaldo conservador por CPU/logs.
- Seguimiento de tokens para sesión actual, día y semana.
- Porcentajes oficiales de sesión y semana desde Claude Code OAuth.
- Widget flotante arrastrable con `--widget`.
- Instalación automática de dependencias desde `requirements.txt`.
- Flujo de instalación sin permisos de administrador.

## Indicadores de estado

### Punto del icono

| Color | Significado |
| --- | --- |
| Amarillo | Claude está generando o usando herramientas |
| Verde | El proceso de Claude está abierto pero inactivo |
| Gris | Claude no está ejecutándose |

### Tooltip

```text
Claude:RUN | S:42% W:27% out:42K wk:189K
```

| Código | Significado |
| --- | --- |
| `RUN` | Claude está ejecutándose y generando activamente |
| `ON` | Claude está ejecutándose pero inactivo |
| `WRK` | Se detectó generación, pero no el proceso |
| `--` | Claude no está ejecutándose |

> `S` y `W` usan el endpoint oficial OAuth de Claude Code cuando está disponible. Si el endpoint no responde, los valores usan una estimación local basada en JSONL y se marcan con `L`.

## Requisitos

| Requisito | Notas |
| --- | --- |
| Windows | La bandeja, el widget y los scripts de instalación apuntan a Windows. |
| Python 3.10+ | Se prefiere `pythonw.exe` para ejecución silenciosa en segundo plano. |
| Claude Code | CLI o extensión de VS Code usando `claude` / `claude.exe`. |
| Paquetes Python | `pystray`, `Pillow` y `psutil`; se instalan automáticamente al iniciar. |
| Inno Setup | Opcional; solo requerido para construir el instalador `.exe`. |

## Inicio Rápido

```bash
git clone https://github.com/<owner>/claude-usage-monitor.git
cd claude-usage-monitor
```

Ejecutar en segundo plano:

```bat
run.bat
```

Ejecutar con widget flotante:

```bat
run.bat --widget
```

Ejecutar con consola de depuración:

```bat
run_debug.bat
```

Ejecutar directamente con Python:

```bash
python main.py
python main.py --widget
```

Instalación opcional con PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File .\Install.ps1 -Startup -Desktop
```

Construcción opcional del instalador, requiere Inno Setup 5 o 6:

```bat
build_installer.bat
```

## Hooks de Claude Code

Los hooks son la señal más confiable para detectar envío de prompts, uso de herramientas y eventos de cierre en tiempo real. Agrega esto a `~/.claude/settings.json`, reemplazando la ruta por la ubicación local del proyecto:

```json
{
  "hooks": {
    "UserPromptSubmit": [
      {
        "matcher": "",
        "hooks": [
          {
            "type": "command",
            "command": "python \"/path/to/hooks/claude_hook.py\""
          }
        ]
      }
    ],
    "PreToolUse": [
      {
        "matcher": "",
        "hooks": [
          {
            "type": "command",
            "command": "python \"/path/to/hooks/claude_hook.py\""
          }
        ]
      }
    ],
    "PostToolUse": [
      {
        "matcher": "",
        "hooks": [
          {
            "type": "command",
            "command": "python \"/path/to/hooks/claude_hook.py\""
          }
        ]
      }
    ],
    "Stop": [
      {
        "matcher": "",
        "hooks": [
          {
            "type": "command",
            "command": "python \"/path/to/hooks/claude_hook.py\""
          }
        ]
      }
    ]
  }
}
```

El hook escribe el estado en:

```text
~/.claude/monitor_state.json
```

Sin hooks, Claude Usage Monitor usa un respaldo conservador basado en CPU y actividad JSONL reciente.

## Uso Oficial

Para coincidir con los valores de **Account & Usage**, la app lee las credenciales OAuth locales de Claude desde:

```text
~/.claude/.credentials.json
```

Si las credenciales locales de Claude están cerca de expirar, la app puede refrescar el token OAuth antes de consultar:

```text
https://api.anthropic.com/api/oauth/usage
```

El uso oficial cacheado se guarda localmente en:

```text
~/.claude/claude_usage_monitor_rate_limits.json
```

## Configuración

Edita las constantes en [`collectors/claude_code.py`](collectors/claude_code.py):

| Constante | Valor | Descripción |
| --- | ---: | --- |
| `SESSION_OUTPUT_LIMIT` | `100_000` | Límite local de tokens de salida para uso de sesión `S`. |
| `WEEKLY_OUTPUT_LIMIT` | `700_000` | Límite local de tokens de salida para uso semanal `W`. |
| `JSONL_ACTIVITY_SECONDS` | `10` | Ventana reciente de JSONL requerida para detección solo por CPU. |
| `STOP_SUPPRESS_SECONDS` | `12` | Ignora cola de CPU/logs después de un hook `Stop`. |
| `OAUTH_USAGE_POLL_SECONDS` | `60` | Segundos entre llamadas al endpoint oficial de uso. |
| `RATE_LIMITS_STALE_SECONDS` | `600` | Edad máxima antes de considerar obsoleto el cache oficial. |
| `HOOK_STALE_SECONDS` | `30` | Edad máxima antes de ignorar estado de hooks. |
| `CPU_GENERATING_THRESHOLD` | `3.0` | Umbral candidato de CPU para detección de respaldo. |

## Artefactos de build

Estos archivos generados se ignoran intencionalmente en Git:

- `app.ico`
- `build/`
- `dist/`
- `installer_output/`
- `*.log`
- `*.lnk`
- `widget_pos.json`
- entornos virtuales y cachés de herramientas

Regenerar el icono para PyInstaller/Inno:

```bash
python make_ico.py
```

Construir el instalador con Inno Setup:

```bat
build_installer.bat
```

## Privacidad

Claude Usage Monitor **no** versiona credenciales, tokens, logs, accesos directos, entornos virtuales, instaladores generados ni estado local de editores/asistentes.

Los datos de ejecución permanecen en el perfil del usuario, principalmente en:

```text
~/.claude/
```

## Arquitectura

```text
main.py
  icono de bandeja, menú y ciclos de sondeo
  ciclo rápido: hooks/proceso/CPU/JSONL reciente -> color del icono
  ciclo lento: escaneo JSONL -> estadísticas de tokens + menú

collectors/
  claude_code.py         uso JSONL, detección de proceso y uso OAuth de Claude
  subprocess_utils.py    helper de subprocesos ocultos en Windows

hooks/
  claude_hook.py                 escritor de estado para hooks de Claude Code
  claude_statusline_bridge.py    puente opcional de rate limits por statusLine

icon_gen.py              generación de icono de bandeja con Pillow
widget.py                widget flotante arrastrable con tkinter
```

## Fuentes de datos

| Señal | Fuente | Latencia típica |
| --- | --- | ---: |
| Proceso abierto | Escaneo de procesos con `psutil` | 2s |
| Actividad de prompt/herramientas | Hooks de Claude Code | casi instantánea |
| Respaldo de generación de texto | CPU + actividad JSONL reciente | 2s |
| Uso de sesión/semana | Endpoint OAuth de Claude | 60s |
| Totales de tokens | `~/.claude/projects/**/*.jsonl` | 30s |
