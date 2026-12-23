# Third-party notices

Plytrace code, mark, SVG chess pieces, palette, charts and heuristic are original to this project and licensed GPL-3.0-or-later. No copied chess artwork is included. Provider attribution and links identify the public source of the user's games. Plytrace is independent and not affiliated with Chess.com.

## Engine and chess rules

- [Stockfish 19 release](https://github.com/official-stockfish/Stockfish/releases/tag/sf_19), GPL v3, downloaded separately to the ignored .tools folder. [Corresponding upstream source](https://github.com/official-stockfish/Stockfish/tree/sf_19) and [license](https://github.com/official-stockfish/Stockfish/blob/sf_19/Copying.txt). Preserve the release's AUTHORS, Copying.txt, source, build instructions and required networks if redistributing. This source repository does not bundle the executable.
- Windows x64 universal ZIP SHA-256 `3c8bf1f9ea66a09350a40df4f632288285ac206d99f33ab5842c408fc30b48a7`. Extracted executable SHA-256 `45bc8e4969147db9c2eb533810637994619bff0eacc81ccfd9854394901bcbd0`. UCI EvalFile `nn-1a298aa575a0.nnue`.
- [python-chess](https://github.com/niklasf/python-chess), PyPI chess 2.0.0, GPL-3.0-or-later. Full matching package and license available via [PyPI](https://pypi.org/project/chess/2.0.0/). Include corresponding source and license when distributing GPL software.
- [chess.js](docs/licenses/chess.js.txt) 1.4.0, BSD-2-Clause, client-side move highlighting and input.
- [Lichess chess-openings](https://github.com/lichess-org/chess-openings/tree/48a8c0e733facfdc9a3723fe882e51ec28014074) by the Lichess contributors, [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). The 3,865 lines in backend/openings.json are derived from a.tsv through e.tsv at the linked revision. Each PGN sequence was legally replayed with python-chess and stored as space-separated UCI keys with ECO and name. The app builds a prefix index locally. No live opening requests.

## Browser runtime

Local copies of upstream notices are under docs/licenses. [React](docs/licenses/react.txt), [React DOM](docs/licenses/react-dom.txt) and [Scheduler](docs/licenses/scheduler.txt) use MIT. [Lucide React](docs/licenses/lucide-react.txt) interface icons use ISC and include the applicable Feather MIT notice. [Inter](docs/licenses/inter.txt) and [Newsreader](docs/licenses/newsreader.txt) are distributed through Fontsource under SIL Open Font License 1.1. Keep the notices with any distributed bundle.

## Service and development tooling

The Python environment installs FastAPI (MIT), Starlette and Uvicorn (BSD), Pydantic (MIT), HTTPX and HTTP Core (BSD), psutil (BSD), filelock (MIT), and transitive dependencies under their respective licenses. Build and test tooling includes TypeScript, Vite, Vitest, ESLint, Prettier, pytest, Ruff, mypy and Playwright. See requirements.txt and frontend/package-lock.json for exact versions. Upstream licenses accompany installed packages in .venv and node_modules. Toolchains, browser and dependency directories are excluded from Git.
