import { loadPyodide } from "./runtime/pyodide.mjs";

async function initialize() {
  const indexURL = new URL("./runtime/", self.location.href).href;
  const [python, archive] = await Promise.all([
    loadPyodide({ indexURL }),
    fetch(indexURL + "bhresist.zip"),
  ]);
  if (!archive.ok) throw new Error("Could not load BHResist");
  python.unpackArchive(await archive.arrayBuffer(), "zip");
  return python.runPython("from calculator import calculate\ncalculate");
}

initialize().then((calculate) => {
  self.onmessage = ({ data: { id, source, temperature, flow, volumetric, fluidType, concentration } }) => {
    try {
      const result = calculate(source, temperature, flow, volumetric, fluidType, concentration);
      self.postMessage({ id, propertiesOnly: source === undefined, result: JSON.parse(result) });
    } catch (error) {
      console.error(error);
      self.postMessage({ id, propertiesOnly: source === undefined, result: { error: "Calculation failed. Check your inputs." } });
    }
  };
  self.postMessage({ ready: true });
}).catch((error) => {
  console.error(error);
  self.postMessage({ failed: true });
});
