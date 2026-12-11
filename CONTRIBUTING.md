# Contributing

Run `sh scripts/verify.sh /tmp/studio-verify` before opening a pull request. Prerequisites: Python with setuptools, wheel and Playwright, a Chromium browser, Node.js, and FFmpeg/FFprobe with Flite. Set `BROWSER_BIN` to use a different local Chromium. This runs syntax, unit, packaging, layout, bilingual and first-run checks without using a paid model. Include changes to both the local workflow and the tests when changing a data or provider contract. Run browser checks of the affected workspace at desktop and narrow widths.

Use generated text and recordings in fixtures. Do not commit purchased books, voice references without permission, generated workspace directories, provider credentials, or requests containing them. Model integrations require explicit local configuration. Tests should use a local stub or mocks, never a paid endpoint.

The project keeps import/splitting, writing, casting, synthesis, and audio assembly independently usable. Preserve standalone entry points when adding orchestration. Keep the original manuscript separate from editable spoken segments and never report a whole-book success until the output is valid.

For UI changes, use the [workflow map](docs/功能地图.md) and attach actual browser screenshots. Document repeat defects in the [correction log](docs/纠错台账.md). A separate reviewer reruns the verification before approval.
