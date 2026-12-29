import { el, main } from "./common.js";

main.append(el("h1", {}, "Stations"), el("p", {}, el("a", { href: "plays" }, "Song list")));
