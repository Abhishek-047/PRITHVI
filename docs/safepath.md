# SafePath Evacuation Routing

## Graph Representation
- Nodes: Road intersections, shelters, hospitals.
- Edges: Road segments with attributes `length_m`, `speed_kph`, `road_class`, `flood_risk`, `landslide_risk`.

## Edge Weighting
Each edge $e$ has a composite cost:
$$C(e) = \alpha \cdot \text{time}(e) + \beta \cdot \text{hazard\_penalty}(e)$$
Edges exceeding the impassable threshold in `config/thresholds.yaml` are assigned $\infty$ (blocked).

## Route Profiles
- **Safest**: Maximizes hazard avoidance ($\beta \gg \alpha$).
- **Fastest**: Minimizes travel time among passable edges ($\alpha \gg \beta$).
- **Balanced**: Pareto-optimal tradeoff between time and risk.
