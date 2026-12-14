# Backend tests

Run from the `backend` folder:

```sh
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest
```

- `test_merge_data.py`: joining games, offers and packages
- `test_solver.py`: exact optima on a hand-solvable toy instance, every filter,
  a brute-force cross-check on 50 random instances and on real teams, the full
  data set, and one test for each of the four bugs fixed in the solver
- `test_api.py`: the FastAPI endpoints `/getData` and `/solve`, request
  validation and CORS
