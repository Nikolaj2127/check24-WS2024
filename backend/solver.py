import pandas as pd
from ortools.linear_solver import pywraplp

# Price column the objective uses for each subscription type
PRICE_COLUMNS = {
    'monthly': 'monthly_price_cents',
    'yearly': 'monthly_price_yearly_subscription_in_cents',
}

# The date picker sends local midnight as a UTC timestamp, and kick-off times are German local time
LOCAL_TIMEZONE = 'Europe/Berlin'


def local_day(value):
    """Calendar day of a date string; timestamps with a time zone are read in German time."""
    timestamp = pd.Timestamp(value)
    if timestamp.tzinfo is not None:
        timestamp = timestamp.tz_convert(LOCAL_TIMEZONE)
    return timestamp.date()


def empty_result(error):
    return {
        'objective_value': None,
        'selected_packages': [],
        'merged_data': [],
        'uncovered': [],
        'error': error,
    }


def solver_function(input_json, merged_data):

    # Get input data from JSON object
    subType = input_json['subType']
    isLive = input_json['isLive']
    isHighlights = input_json['isHighlights']
    teams = input_json['teams']
    tournaments = input_json['tournaments']
    dates = input_json['dates']

    if subType not in PRICE_COLUMNS:
        return empty_result(f"Unknown subscription type: {subType}")
    price_column = PRICE_COLUMNS[subType]

    # Work on a copy: main.py passes the shared data set to every request
    merged_data = merged_data.copy()

    # Monthly plans can only use packages that are sold monthly
    if subType == 'monthly':
        merged_data = merged_data.dropna(subset=['monthly_price_cents'])

    # Filter for specific teams
    if teams:
        merged_data = merged_data[merged_data['team_home'].isin(teams) | merged_data['team_away'].isin(teams)]

    # Filter for specific tournaments
    if tournaments:
        merged_data = merged_data[merged_data['tournament_name'].isin(tournaments)]

    # Filter for live games and/or highlights
    isLiveAndHighlights = isLive and isHighlights
    if isLive and not isHighlights:
        merged_data = merged_data[merged_data['live'] == 1]  # Keep only offers that show the game live
    elif isHighlights and not isLive:
        merged_data = merged_data[merged_data['highlights'] == 1]  # Keep only offers that show highlights

    # Filter games by day; both the first and the last selected day are included
    if dates and len(dates) == 2 and dates[0] and dates[1]:
        start_day, end_day = local_day(dates[0]), local_day(dates[1])
        game_day = pd.to_datetime(merged_data['starts_at']).dt.date
        merged_data = merged_data[(game_day >= start_day) & (game_day <= end_day)]

    if merged_data.empty:
        return {**empty_result(""), 'objective_value': 0}

    # Real price of each package
    prices = merged_data.groupby('streaming_package_id')[price_column].first()

    # Create the mip solver with the SCIP backend.
    solver = pywraplp.Solver.CreateSolver("SCIP")
    if not solver:
        return empty_result("The SCIP solver is not available.")

    # One yes/no variable per package: is it part of the combination?
    package_vars = {pkg_id: solver.BoolVar(str(pkg_id)) for pkg_id in prices.index}

    # Coverage constraints: each game needs at least one chosen package that shows it.
    # With live and highlights, a game needs both; a game that no package shows in one
    # of those ways cannot be covered, so it is reported instead of making the model infeasible.
    uncovered = []
    for game_id, offers in merged_data.groupby('game_id'):
        if isLiveAndHighlights:
            requirements = {
                'live': offers.loc[offers['live'] == 1, 'streaming_package_id'],
                'highlights': offers.loc[offers['highlights'] == 1, 'streaming_package_id'],
            }
        else:
            requirements = {'coverage': offers['streaming_package_id']}

        for kind, packages in requirements.items():
            if packages.empty:
                uncovered.append({'game_id': int(game_id), 'missing': kind})
                continue
            constraint = solver.Constraint(1, solver.infinity(), f'{kind}_{game_id}')
            for pkg_id in packages.unique():
                constraint.SetCoefficient(package_vars[pkg_id], 1)

    # Objective: minimise the total price. Free packages cost 1 cent inside the model,
    # so the solver never adds a free package that no game needs.
    objective = solver.Objective()
    for pkg_id, var in package_vars.items():
        objective.SetCoefficient(var, max(int(prices[pkg_id]), 1))
    objective.SetMinimization()

    status = solver.Solve()  # Run the solver
    if status != pywraplp.Solver.OPTIMAL:
        return empty_result("The problem does not have an optimal solution.")

    selected_packages = [int(pkg_id) for pkg_id, var in package_vars.items() if var.solution_value() > 0.5]
    print(f"Solved {len(package_vars)} packages, {solver.NumConstraints()} constraints "
          f"in {solver.wall_time()} ms: {selected_packages}")

    return {
        'objective_value': float(prices[selected_packages].sum()),  # the real price, free packages at 0
        'selected_packages': selected_packages,
        'merged_data': merged_data.to_dict(orient='records'),
        'uncovered': uncovered,
        'error': "",
    }
