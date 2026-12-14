# Streaming package optimizer

My project for the CHECK24 GenDev scholarship (winter 2024/25). A football fan picks teams, tournaments and dates; the app finds the cheapest combination of streaming packages that shows every chosen game, live, as highlights, or both.

The backend models this as a **weighted set cover problem** and solves it exactly as a mixed-integer program with OR-Tools and SCIP. The frontend is React and TypeScript with MUI.

## Results

Data set: 5,600+ games with at least one offer, 36 streaming packages and 32,000+ offers.

| Request | Time | Cheapest combination |
| --- | ---: | --- |
| All games, yearly plans | about 0.4 s | 7 packages, 66.91 € a month |
| All games, monthly plans | about 0.3 s | 6 packages, 80.96 € a month |
| All games, live and highlights | about 1.6 s | 8 packages; 90 games have no live offer and are reported |
| One team (Bayern München) | about 15 ms | 2 packages |

Times are the median of five runs of the solver function, filtering included, on a 2-core cloud machine. Every result is proven optimal.

## The model

- **Variables:** one yes/no variable per streaming package.
- **Constraints:** for each game, the chosen packages must include at least one that shows it. With live and highlights, each game needs one package for each. A game that no package can show that way is returned in `uncovered` instead of making the problem infeasible.
- **Objective:** the total price of the chosen packages, monthly or yearly. Inside the model, free packages cost 1 cent, so the solver never adds a free package that no game needs; the reported price is the real one.

## Tests

```sh
cd backend
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest
```

86 tests check data merging, every filter, the API endpoints and the solver itself. The solver is checked against brute force: on 50 random instances and on real teams, trying every combination of packages gives the same optimal price.

The tests found four bugs, now fixed:

1. Asking for live games and highlights across all games made the model infeasible, because 90 games have no live offer. Those games are now reported and the rest are still covered.
2. The solver changed the shared data set: it set free packages to 1 cent for every later request, so the frontend showed 0.01 € instead of 0 €.
3. Games on the last selected day were dropped, because the dates were compared as text. Dates are now compared by calendar day in German time.
4. An unknown subscription type crashed the solver. The API now rejects it with status 422.

## Running it

Backend (Python 3.10 or newer):

```sh
cd backend
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
python main.py                  # serves on http://localhost:4000
```

Frontend (Node.js):

```sh
npm install
npm start                       # opens http://localhost:3000
```

## Ideas for later

- Compare monthly and yearly plans for the chosen time span and suggest the cheaper one.
- Cache the latest games instead of reading the CSV files at start-up.
- Select several teams and tournaments at once.
- Fix the result page sometimes needing a reload to show the price.
