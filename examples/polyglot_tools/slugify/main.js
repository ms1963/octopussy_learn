let input = "";
process.stdin.on("data", (c) => (input += c));
process.stdin.on("end", () => {
  const args = JSON.parse(input || "{}");
  if (typeof args.title !== "string") {
    console.log(JSON.stringify({ content: "title must be a string", isError: true }));
    return;
  }
  const max = Number.isInteger(args.maxLength) ? args.maxLength : 60;
  const slug = args.title
    .normalize("NFKD").replace(/[\u0300-\u036f]/g, "")
    .toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "")
    .slice(0, max).replace(/-+$/g, "");
  console.log(JSON.stringify({ content: slug, isError: false, data: { length: slug.length } }));
});
