from routing.engine import safest_weight, shortest_path_route


def safest_route(graph, origin_lon, origin_lat, dest_lon, dest_lat):
    return shortest_path_route(
        graph, origin_lon, origin_lat, dest_lon, dest_lat, safest_weight, "safest"
    )
