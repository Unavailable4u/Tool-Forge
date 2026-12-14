# Third-party code and authorship

* **ToolForge** (everything under `src/`, `tests/`, `bench/`, `demo/`, `examples/`, `docs/`) is original work in this
  repository.
* **MiniLocker** (https://github.com/shaikh-dotcom/MiniLocker, MIT) is an external dependency by the same author. It is
  consumed as a git submodule at `third_party/minilocker`, pinned to one commit, and imported only through
  `src/toolforge/sandbox/minilocker_runner.py`. No MiniLocker source file is copied, vendored or modified in this
  repository. Any change MiniLocker itself needs is made in the MiniLocker repository and then adopted by moving the pin.
* Python packages are listed with exact versions in `pyproject.toml` and keep their own licenses.
* **The website** (`site/`) is authored in this repository: its text, CSS, JavaScript, logo, diagrams and gate icons are
  original work, drawn as inline SVG. It sets its type in Archivo, Source Serif 4 and IBM Plex Mono (all SIL Open Font License 1.1, files and licences in
  `site/src/fonts/`), served from the site's own origin, so it loads nothing
  from a third party, and it contains no stock imagery. If the official GitHub mark is ever used instead of the generic icon, it comes from GitHub's own published asset under
  their logo guidelines and is recorded here. The social image is rendered from `docs/assets/cover.svg`.
* **The dashboard's typefaces** are Besley, Source Serif 4 and IBM Plex Mono (SIL Open Font License 1.1), in
  `src/toolforge/dashboard/static/`, served by the dashboard itself. The licences of the first two are beside the files.
