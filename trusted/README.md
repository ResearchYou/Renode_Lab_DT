# The grader

docs/SCENARIO.md maps the folders, docs/INSTRUCTOR.md explains checks and margins. Tests, on any host with gcc:

```bash
LABKIT_DIR=<hub>/factory/kit python3 -m pytest trusted/tests   # twin, checker, grader, levels, mutants
make -C trusted/tests check                                    # C tests of codec, reference, ISO-TP, UDS
```

`trusted/twin/host_matrix.py LEVEL` prints what every mutant fails; `trusted/twin/pack.py LEVEL OUT` makes the pack for
`lab batch`. Images: `lab build SRC --image renode-lab/vangate:TAG-lN --dockerfile docker/Dockerfile --build-arg VG_LEVEL=N`.
`trusted/tools/margins.py --image TAG --commit SHA LEVEL=RUN ...` writes docs/margins.json from passed reference runs.
