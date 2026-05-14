# Claude Usage Monitor

Aplicación de bandeja del sistema para Windows que muestra el estado en tiempo real de Claude Code y registra el consumo de tokens de Claude.

## Funciones

- Icono en la bandeja del sistema con estado en vivo de Claude
- Detección en tiempo real de la actividad de Claude Code mediante monitoreo de CPU y hooks
- Seguimiento del consumo de tokens (chat actual / hoy / semana) desde logs JSONL de Claude Code
- Porcentajes oficiales de sesión y semana desde la API OAuth de Claude Code
- Widget flotante arrastrable opcional (flag `--widget`)
- Instalación automática de dependencias en el primer inicio

## Indicadores de estado

Claude tiene un indicador de color en el icono de la bandeja:

| Color | Significado |
|-------|-------------|
| Amarillo | Generando respuesta o usando herramientas |
| Verde | Proceso en ejecución, inactivo |
| Gris | No está en ejecución |

Formato del tooltip: `Claude:RUN | S:42% W:27% out:42K wk:189K`

Nota: `S` y `W` usan el endpoint oficial `api/oauth/usage` con las credenciales OAuth locales de Claude Code. Si la API no responde, el monitor cae temporalmente al cálculo local basado en `SESSION_OUTPUT_LIMIT`, `WEEKLY_OUTPUT_LIMIT` y los tokens de salida guardados en JSONL; en ese caso el tooltip marca el valor como `L`.

| Código | Estado |
|--------|--------|
| `RUN` | En ejecución y generando activamente |
| `ON` | En ejecución, inactivo |
| `WRK` | Generando (proceso no detectado) |
| `--` | No está en ejecución |

## Requisitos

- Python 3.10+
- Claude Code CLI (`claude` / extensión de VS Code `anthropic.claude-code`)
- Las dependencias se instalan automáticamente en el primer inicio: `pystray`, `Pillow`, `psutil`

## Instalación

```bash
git clone https://github.com/<owner>/claude-usage-monitor.git
cd claude-usage-monitor
```

No hace falta ejecutar `pip install` manualmente: las dependencias se instalan automáticamente en el primer inicio.

## Ejecución

```bat
run.bat           # en segundo plano silencioso (pythonw, sin consola)
run_debug.bat     # con ventana de consola (muestra errores)
run.bat --widget  # con widget flotante arrastrable
```

O directamente:

```bash
python main.py
python main.py --widget
```

## Integración con hooks de Claude Code

Para obtener el estado de trabajo en tiempo real (punto amarillo durante la generación), registra hooks en `~/.claude/settings.json`:

```json
{
  "hooks": {
    "UserPromptSubmit": [
      {
        "matcher": "",
        "hooks": [{ "type": "command", "command": "python \"/path/to/hooks/claude_hook.py\"" }]
      }
    ],
    "PreToolUse": [
      {
        "matcher": "",
        "hooks": [{ "type": "command", "command": "python \"/path/to/hooks/claude_hook.py\"" }]
      }
    ],
    "PostToolUse": [
      {
        "matcher": "",
        "hooks": [{ "type": "command", "command": "python \"/path/to/hooks/claude_hook.py\"" }]
      }
    ],
    "Stop": [
      {
        "matcher": "",
        "hooks": [{ "type": "command", "command": "python \"/path/to/hooks/claude_hook.py\"" }]
      }
    ]
  }
}
```

El hook escribe en `~/.claude/monitor_state.json`. Sin hooks, la generación activa se detecta con un respaldo conservador de CPU + actividad JSONL reciente. Las marcas de tiempo de archivos JSONL tambien se usan para historial de tokens/actividad.

## Uso oficial de Claude

Para que `S` y `W` coincidan con **Account & Usage**, el monitor lee `~/.claude/.credentials.json` y consulta `https://api.anthropic.com/api/oauth/usage`. El resultado se cachea en `~/.claude/claude_usage_monitor_rate_limits.json`.

## Privacidad

Claude Usage Monitor no incluye credenciales, tokens, logs, accesos directos, entornos virtuales, instaladores generados ni estado local de editores/asistentes en el repositorio. Los datos de ejecucion quedan en la carpeta de usuario, principalmente `~/.claude/`, y los artefactos generados del proyecto estan cubiertos por `.gitignore`.

## Configuración

Edita las constantes al inicio de `collectors/claude_code.py`:

| Constante | Valor predeterminado | Descripción |
|-----------|----------------------|-------------|
| `SESSION_OUTPUT_LIMIT` | `100_000` | Tokens de salida para el cálculo local de uso de sesión `S` |
| `WEEKLY_OUTPUT_LIMIT` | `700_000` | Tokens de salida para el cálculo local de uso semanal `W` |
| `JSONL_ACTIVITY_SECONDS` | `10` | Ventana de JSONL reciente requerida para deteccion por CPU |
| `STOP_SUPPRESS_SECONDS` | `12` | Segundos para ignorar cola de CPU/logs tras un hook `Stop` |
| `OAUTH_USAGE_POLL_SECONDS` | `60` | Segundos entre consultas a la API oficial de uso |
| `RATE_LIMITS_STALE_SECONDS` | `600` | Segundos antes de descartar el cache oficial usado como fallback |
| `HOOK_STALE_SECONDS` | `30` | Se ignora el estado de hooks más antiguo que este valor |
| `CPU_GENERATING_THRESHOLD` | `3.0` | Umbral de CPU candidato para la deteccion de generacion de respaldo |

## Artefactos de build

Los archivos generados como `app.ico`, `installer_output/`, `dist/`, `build/`, logs, accesos directos, entornos virtuales y estado local de editores/asistentes se ignoran intencionalmente en Git. Para regenerar `app.ico` para PyInstaller, ejecuta:

```bash
python make_ico.py
```

## Arquitectura

```
main.py                  - icono de bandeja, menú, ciclos de sondeo
  ├── ciclo rápido (2s)  - revisión de CPU + estado de hooks -> color del icono
  └── ciclo lento (30s)  - escaneo JSONL -> estadísticas de tokens + menú

collectors/
  claude_code.py         - Claude Code: tokens JSONL + proceso + CPU + estado de hooks
  subprocess_utils.py    - run_hidden() para subprocesos sin consola

hooks/
  claude_hook.py         - manejador de hooks de Claude Code, escribe ~/.claude/monitor_state.json
  claude_statusline_bridge.py - wrapper experimental de statusLine, no requerido por defecto

icon_gen.py              - icono RGBA 64x64 con Pillow, animación GIF, indicador de estado
widget.py                - widget flotante arrastrable con tkinter
```

## Fuentes de datos

| Señal | Fuente | Latencia |
|-------|--------|----------|
| Proceso en ejecución | `psutil` | 2s |
| Generando (uso de herramientas) | Hooks de Claude Code | ~instantáneo |
| Generando (texto) | Monitoreo de CPU + actividad JSONL reciente vía `psutil` | 2s |
| Uso sesión/semana | `https://api.anthropic.com/api/oauth/usage` | 60s |
| Conteo de tokens | `~/.claude/projects/**/*.jsonl` | 30s |
