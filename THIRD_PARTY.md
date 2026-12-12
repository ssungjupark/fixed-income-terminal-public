# Runtime notices

The application runs unmodified Pyodide distribution files installed by npm at build time. Pyodide is available under the Mozilla Public License 2.0. Its Python standard library and WebAssembly interpreter include CPython code distributed under the Python Software Foundation License. The published version and integrity hashes are in package-lock.json.

- [Pyodide source and license](https://github.com/pyodide/pyodide)
- [Mozilla Public License 2.0](https://www.mozilla.org/MPL/2.0/)
- [Python licensing and included notices](https://docs.python.org/3/license.html)

분석 화면에는 Pyodide 릴리스의 NumPy, SciPy, Pydantic 및 해당 종속 wheel을 포함합니다. 고정 버전과 SHA-256은 배포된 /runtime/pyodide-lock.json에, 각 라이선스 고지는 원본 wheel의 dist-info 디렉터리에 포함됩니다.
