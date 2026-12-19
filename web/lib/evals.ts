import fs from "fs";
import path from "path";
import type { EvalLast } from "./types";

// Read while the site is built, so a page always shows the numbers of the commit it was built from.
export function loadEvals(): EvalLast {
  return JSON.parse(fs.readFileSync(path.join(process.cwd(), "..", "evals", "last.json"), "utf8")) as EvalLast;
}
