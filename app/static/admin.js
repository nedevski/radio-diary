import { stations } from "./admin-stations.js";
import { el, main } from "./common.js";

main.append(el("h1", {}, "Admin"), stations());
