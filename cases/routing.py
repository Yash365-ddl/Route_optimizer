"""
Route optimization logic - same algorithm as the Streamlit prototype
(OR-Tools TSP over haversine distance), kept standalone so it has no
dependency on Django models and can be unit-tested or reused directly.
"""

import numpy as np
from ortools.constraint_solver import routing_enums_pb2, pywrapcp


def haversine_km(lat1, lon1, lat2, lon2):
    R = 6371
    dlat = np.radians(lat2 - lat1)
    dlon = np.radians(lon2 - lon1)
    a = np.sin(dlat / 2) ** 2 + np.cos(np.radians(lat1)) * np.cos(np.radians(lat2)) * np.sin(dlon / 2) ** 2
    return R * 2 * np.arcsin(np.sqrt(a))


def build_distance_matrix(coords):
    n = len(coords)
    mat = np.zeros((n, n))
    for i in range(n):
        for j in range(n):
            if i != j:
                mat[i][j] = haversine_km(coords[i][0], coords[i][1], coords[j][0], coords[j][1])
    return (mat * 1000).astype(int)  # meters, OR-Tools wants integers


def solve_tsp(coords, start_index=0, time_limit_seconds=5):
    """Returns the visiting order as a list of indices into coords."""
    if len(coords) < 2:
        return list(range(len(coords)))

    dist_matrix = build_distance_matrix(coords)
    manager = pywrapcp.RoutingIndexManager(len(coords), 1, start_index)
    routing = pywrapcp.RoutingModel(manager)

    def dist_callback(from_idx, to_idx):
        return dist_matrix[manager.IndexToNode(from_idx)][manager.IndexToNode(to_idx)]

    transit_idx = routing.RegisterTransitCallback(dist_callback)
    routing.SetArcCostEvaluatorOfAllVehicles(transit_idx)

    params = pywrapcp.DefaultRoutingSearchParameters()
    params.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    params.local_search_metaheuristic = routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
    params.time_limit.FromSeconds(time_limit_seconds)

    solution = routing.SolveWithParameters(params)
    route = []
    index = routing.Start(0)
    while not routing.IsEnd(index):
        route.append(manager.IndexToNode(index))
        index = solution.Value(routing.NextVar(index))
    return route


def route_total_km(coords_in_order):
    total = 0
    for i in range(len(coords_in_order) - 1):
        lat1, lon1 = coords_in_order[i]
        lat2, lon2 = coords_in_order[i + 1]
        total += haversine_km(lat1, lon1, lat2, lon2)
    return total
