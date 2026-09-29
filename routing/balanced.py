from routing.engine import balanced_weight_factory, shortest_path_route


def balanced_route(graph, origin_lon, origin_lat, dest_lon, dest_lat, alpha=None, beta=None):
    weight = balanced_weight_factory(graph, alpha=alpha, beta=beta)
    return shortest_path_route(
        graph, origin_lon, origin_lat, dest_lon, dest_lat, weight, "balanced"
    )
