# Publishing oz-input

1. Check that [oz-input](https://pypi.org/project/oz-input/) is available to
   your PyPI account. The distribution name in `pyproject.toml` and the Python
   import name `oz_input` are independent. Choose a license before distributing
   the code for reuse. Add its text and SPDX identifier to the project.
2. [Register on PyPI](https://pypi.org/account/register/), verify your email,
   and enable two-factor authentication. For a first manual upload, create
   an [account-wide API token](https://pypi.org/manage/account/#api-tokens).
   Keep it out of source control and shell history.
3. Use a clean checkout and a fresh virtual environment with a current Python.
   Set an unused version in `pyproject.toml` for each release. Build into an
   empty directory so only this release can be uploaded.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip build twine
release_dir=$(mktemp -d)
python -m build --outdir "$release_dir"
python -m twine check --strict "$release_dir"/*
python -m pip install "$release_dir"/*.whl
python -m unittest discover -s tests -v
```

4. Once the checks pass, upload both the wheel and the source distribution.
   Enter the token including its `pypi-` prefix at the password prompt.

```sh
python -m twine upload --username __token__ "$release_dir"/*
```

5. Verify the release with `python -m pip install oz-input` in a new
   environment. Revoke the initial token. For subsequent uploads, use
   a project-scoped token or [Trusted Publishing](https://docs.pypi.org/trusted-publishers/).

See the [Python Packaging User Guide](https://packaging.python.org/en/latest/tutorials/packaging-projects/)
for an optional rehearsal on TestPyPI, which uses separate credentials.
