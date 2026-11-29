// Render command output as text. Interpret common SGR colors and emphasis;
// discard other terminal controls such as OSC hyperlinks and cursor movement.
const palette = ["#798481", "#ff9991", "#ade7a2", "#e7d18b", "#a4c8ff", "#d8b4ef", "#98dbdb", "#f4f6f4"];
export function ansiRuns(text) {
  const runs = [];
  let style = {};
  let offset = 0;
  const controls = /\x1b\][\s\S]*?(?:\x07|\x1b\\)|\x1b\[([0-?]*)([ -/]*)([@-~])|[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/g;
  for (const match of text.matchAll(controls)) {
    if (match.index > offset) runs.push({ text: text.slice(offset, match.index), style });
    offset = match.index + match[0].length;
    if (match[3] !== "m") continue;
    style = { ...style };
    const codes = match[1].split(";").map(Number);
    for (let i = 0; i < codes.length; i++) {
      const code = codes[i];
      if (code === 0) style = {};
      else if (code === 1) style.fontWeight = "bold";
      else if (code === 22) delete style.fontWeight;
      else if (code === 4) style.textDecoration = "underline";
      else if (code === 24) delete style.textDecoration;
      else if (code === 39) delete style.color;
      else if (code === 49) delete style.backgroundColor;
      else if (code === 38 || code === 48) i += codes[i + 1] === 2 ? 4 : 2;
      else if (code >= 30 && code <= 37 || code >= 90 && code <= 97) style.color = palette[code % 10];
      else if (code >= 40 && code <= 47 || code >= 100 && code <= 107) style.backgroundColor = palette[code % 10];
    }
  }
  if (offset < text.length) runs.push({ text: text.slice(offset), style });
  return runs;
}
