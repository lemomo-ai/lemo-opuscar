# Lemo-Opuscar for Antigravity

Lemo-Opuscar packages 99 visual styles, directing and production guides, and a code-based film-rendering toolkit. The bundled `lemo-opuscar` skill activates when you ask Antigravity to make a film, choose a style, or adapt a style.

## Install

From the root of a Lemo-Opuscar clone, validate and install the plugin with the Antigravity CLI:

```sh
agy plugin validate --strict ./plugin
agy plugin install ./plugin
```

Alternatively, place a copy of this `plugin` directory in the workspace's `.agents/plugins/lemo-opuscar/` folder or the global `~/.gemini/config/plugins/lemo-opuscar/` folder. Restart or open a new Antigravity conversation after installing.

## Use

Describe the film you want, for example:

```text
Make a 30-second film in the Neon Tubes style about the coffee farm my family runs.
```

To start the skill directly, type `/lemo-opuscar`. On first use, the skill prepares or updates the Lemo-Opuscar library in `~/lemo-opuscar` and reports any missing system requirements. It installs core packages when you request film production; voice and music packages are added only when needed.

See the [style gallery](https://lemomo-ai.github.io/lemo-opuscar/) and the [main README](https://github.com/lemomo-ai/lemo-opuscar#readme) for workflow details and prerequisites. This plugin uses the same skill and setup script as the Claude Code plugin.

## License and attribution

Lemo-Opuscar is by Lemomo (LemoLab). Its code is MIT-licensed; its documentation, including the bundled skill, is CC BY-NC 4.0. The plugin manifest identifies both. See the [license terms](https://github.com/lemomo-ai/lemo-opuscar/blob/main/LICENSE) and [repository](https://github.com/lemomo-ai/lemo-opuscar). Third-party material retains its own terms.
