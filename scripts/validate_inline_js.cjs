const fs = require("fs");
const vm = require("vm");
const html = fs.readFileSync("index.html", "utf8");
const blocks = [...html.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/gi)]
  .filter(([, attrs, body]) => body.trim() && !/application\/(ld\+)?json/i.test(attrs));
if (!blocks.length) throw new Error("No inline JavaScript blocks found.");
for (let i = 0; i < blocks.length; i++) {
  new vm.Script(blocks[i][2], { filename: "index.html:inline-script-" + (i + 1) });
}
console.log("Parsed " + blocks.length + " inline JavaScript block(s) successfully.");
