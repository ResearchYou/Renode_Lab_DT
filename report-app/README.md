# The report of a run

One HTML file with nothing outside it: verdict, what failed and why, then the evidence. It is the document for the
instructor and the archive; the participant sees the same checks in the panel ([ide/README.md](../ide/README.md)).

- The harness fills it: [generate_report.py](../docker/scripts/generate_report.py) puts the data in place of
  `// __REPORT_DATA_PLACEHOLDER__`. The checks themselves are in [checks.py](../docker/scripts/checks.py).
- The shape of the data: [src/types.ts](src/types.ts). Data of older reports, without reasons, still shows.
- Light or dark after the reader's system, any width, and it prints.

```bash
npm ci
npm test         # what the report says; needs Node 22.18 or later, and no npm ci
npm run build    # dist/index.html, which the Docker build copies to scripts/report_template.html
```
