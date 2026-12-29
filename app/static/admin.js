import { aliases, unmatched } from "./admin-matching.js";
import { health, stations } from "./admin-stations.js";
import { el, main } from "./common.js";

main.append(el("h1", {}, "Admin"), stations(), health(), unmatched(), aliases());
