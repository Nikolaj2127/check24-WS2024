# Backend tests

Run from the `backend` folder:

```sh
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest
```

- `test_merge_data.py`: joining games, offers and packages
- `test_solver.py`: exact optima on a hand-solvable toy instance, every filter,
  a brute-force cross-check on 50 random instances and on real teams, and the
  full data set
- `test_api.py`: the FastAPI endpoints `/getData` and `/solve`, request
  validation and CORS

Four tests are marked `xfail`: each documents a known bug and fails today.
When a bug is fixed, pytest reports that test as XPASS; delete its marker then.

1. Live + highlights on the full data set is infeasible, because 90 games have
   no live offer.
2. `solver_function` changes the caller's DataFrame: free packages are set to
   1 cent in main.py's shared data (this is why the frontend shows no 0 € price).
3. Games on the last day of a selected date range are dropped (ISO midnight
   compared as a string).
4. An unknown `subType` crashes with an undefined `price`.
