# Contributing to CaptionForge

Use [Discussions](https://github.com/sameerwork0207/CaptionForge/discussions) for setup questions and design proposals. Search existing issues before reporting a bug. Follow the [code of conduct](CODE_OF_CONDUCT.md) and report vulnerabilities [privately](SECURITY.md).

## Local development

Fork the repository, clone your fork and create a focused branch. Follow the [native setup](README.md#native-installation) and activate the backend virtual environment. From the repository root run

```sh
cd backend
python -m pip install -r requirements-dev.txt
python -m pytest -m "not model and not e2e"
cd ../frontend
npm ci
npm test
npm run typecheck
npm run lint
npm run build
```

For changes to recognition, media handling or the editor, run the relevant [integration tests](docs/TESTING.md). Include actual results and explain skips. The manual GitHub workflow downloads the base model and runs the model and browser suites.

## Pull requests

- Describe the user-visible problem, the fix and how you tested it. Add a regression test for a bug.
- Preserve local processing and single-worker job recovery. Discuss new network calls or dependencies first.
- Keep the TypeScript contract and Python response models aligned. Review golden subtitle changes byte for byte.
- Use synthetic fixtures you have permission to share. Remove personal paths, job links and transcripts from logs and screenshots.
- Commit the npm lockfile with dependency changes. Update the changelog for user-facing changes.
- Submit only work you have the right to contribute. Identify third-party sources and their terms.
