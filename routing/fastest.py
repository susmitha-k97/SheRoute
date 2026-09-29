from routing.engine import fastest_weight, shortest_path_route


def fastest_route(graph, origin_lon, origin_lat, dest_lon, dest_lat):
    return shortest_path_route(
        graph, origin_lon, origin_lat, dest_lon, dest_lat, fastest_weight, "fastest"
    )
