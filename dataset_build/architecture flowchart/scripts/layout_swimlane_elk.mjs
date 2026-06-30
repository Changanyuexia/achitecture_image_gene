#!/usr/bin/env node
import ELK from "elkjs/lib/elk.bundled.js";

const input = await readStdin();
const payload = JSON.parse(input || "{}");
const ir = payload.ir || {};
const laneContentWidth = Number(payload.laneContentWidth || 420);
const laneContentHeight = Number(payload.laneContentHeight || 404);
const containers = (ir.containers || []).filter((container) => container.kind === "swimlane");
const nodes = (ir.nodes || []).filter((node) => node.kind !== "bus");
const nodesByContainer = new Map();
const laneIndexById = new Map(containers.map((container, index) => [String(container.id), index]));
const nodeById = new Map(nodes.map((node) => [String(node.id), node]));
const crossMetaByNode = buildCrossMeta(ir.edges || []);

for (const node of nodes) {
  const key = String(node.container || "");
  if (!nodesByContainer.has(key)) {
    nodesByContainer.set(key, []);
  }
  nodesByContainer.get(key).push(node);
}

const elk = new ELK();
const positions = {};
for (const container of containers) {
  const laneId = String(container.id);
  const laneInputNodes = nodesByContainer.get(laneId) || [];
  const components = connectedComponents(laneInputNodes, ir.edges || []);
  const arranged = await layoutLaneComponents(laneId, components, ir.edges || []);
  for (const [nodeId, box] of Object.entries(arranged)) {
    positions[nodeId] = box;
  }
}

process.stdout.write(JSON.stringify(positions));

function nodeWidth(node, maxWidth) {
  const label = String(node.label || "");
  const base = node.kind === "data_store" ? 158 : 140;
  return Math.min(Math.max(base, Math.min(190, label.length * 12 + 40)), Math.max(110, maxWidth));
}

function nodeHeight(node) {
  return node.kind === "data_store" ? 56 : 46;
}

function buildCrossMeta(edges) {
  const meta = new Map();
  for (const edge of edges) {
    const source = nodeById.get(String(edge.source));
    const target = nodeById.get(String(edge.target));
    if (!source || !target || source.container === target.container) {
      continue;
    }
    const sourceLane = laneIndexById.get(String(source.container));
    const targetLane = laneIndexById.get(String(target.container));
    if (sourceLane === undefined || targetLane === undefined) {
      continue;
    }
    const forward = targetLane > sourceLane;
    const sourceMeta = getNodeMeta(meta, String(edge.source));
    const targetMeta = getNodeMeta(meta, String(edge.target));
    if (forward) {
      sourceMeta.forwardOut += 1;
      targetMeta.forwardIn += 1;
    } else {
      sourceMeta.feedbackOut += 1;
      targetMeta.feedbackIn += 1;
    }
  }
  return meta;
}

function getNodeMeta(meta, nodeId) {
  if (!meta.has(nodeId)) {
    meta.set(nodeId, { forwardIn: 0, forwardOut: 0, feedbackIn: 0, feedbackOut: 0 });
  }
  return meta.get(nodeId);
}

function connectedComponents(laneNodes, edges) {
  const ids = new Set(laneNodes.map((node) => String(node.id)));
  const byId = new Map(laneNodes.map((node) => [String(node.id), node]));
  const adjacency = new Map(laneNodes.map((node) => [String(node.id), new Set()]));
  for (const edge of edges) {
    const source = String(edge.source || "");
    const target = String(edge.target || "");
    if (!ids.has(source) || !ids.has(target)) {
      continue;
    }
    adjacency.get(source).add(target);
    adjacency.get(target).add(source);
  }
  const seen = new Set();
  const components = [];
  for (const node of laneNodes) {
    const start = String(node.id);
    if (seen.has(start)) {
      continue;
    }
    const stack = [start];
    seen.add(start);
    const componentIds = [];
    while (stack.length) {
      const current = stack.pop();
      componentIds.push(current);
      for (const next of adjacency.get(current) || []) {
        if (!seen.has(next)) {
          seen.add(next);
          stack.push(next);
        }
      }
    }
    components.push(componentIds.map((id) => byId.get(id)).filter(Boolean));
  }
  return components.sort((a, b) => componentScore(a) - componentScore(b));
}

async function layoutLaneComponents(laneId, components, edges) {
  if (!components.length) {
    return {};
  }
  const columns = chooseColumnCount(components);
  const columnGap = 18;
  const columnWidth = (laneContentWidth - columnGap * (columns - 1)) / columns;
  const lanes = Array.from({ length: columns }, () => []);
  for (const component of components) {
    lanes[columnForComponent(component, columns)].push(component);
  }
  const result = {};
  for (let columnIndex = 0; columnIndex < columns; columnIndex += 1) {
    const columnComponents = lanes[columnIndex];
    if (!columnComponents.length) {
      continue;
    }
    const laidOutComponents = [];
    let totalHeight = 0;
    for (let index = 0; index < columnComponents.length; index += 1) {
      const component = columnComponents[index];
      const laidOut = await layoutComponent(`${laneId}_c${columnIndex}_${index}`, component, edges, columnWidth);
      laidOutComponents.push(laidOut);
      totalHeight += laidOut.height;
    }
    const componentGap = Math.max(18, Math.min(34, (laneContentHeight - totalHeight) / Math.max(1, columnComponents.length - 1)));
    const stackHeight = totalHeight + componentGap * (columnComponents.length - 1);
    let y = Math.max(0, (laneContentHeight - stackHeight) / 2);
    const x = columnIndex * (columnWidth + columnGap);
    for (const laidOut of laidOutComponents) {
      for (const [nodeId, box] of Object.entries(laidOut.positions)) {
        result[nodeId] = {
          x: x + Math.max(0, (columnWidth - laidOut.width) / 2) + box.x,
          y: y + box.y,
          width: box.width,
          height: box.height
        };
      }
      y += laidOut.height + componentGap;
    }
  }
  return result;
}

async function layoutComponent(componentId, componentNodes, edges, maxWidth) {
  const ids = new Set(componentNodes.map((node) => String(node.id)));
  const graph = {
    id: componentId,
    layoutOptions: {
      "elk.algorithm": "layered",
      "elk.direction": "DOWN",
      "elk.edgeRouting": "ORTHOGONAL",
      "elk.layered.crossingMinimization.strategy": "LAYER_SWEEP",
      "elk.layered.nodePlacement.strategy": "BRANDES_KOEPF",
      "elk.spacing.nodeNode": "22",
      "elk.layered.spacing.nodeNodeBetweenLayers": "34",
      "elk.padding": "[top=0,left=0,bottom=0,right=0]"
    },
    children: componentNodes.map((node) => ({
      id: String(node.id),
      width: nodeWidth(node, maxWidth),
      height: nodeHeight(node)
    })),
    edges: edges
      .filter((edge) => ids.has(String(edge.source)) && ids.has(String(edge.target)))
      .filter((edge) => edge.kind !== "feedback" && edge.kind !== "loop")
      .map((edge, index) => ({
        id: `${componentId}_e${index}`,
        sources: [String(edge.source)],
        targets: [String(edge.target)]
      }))
  };
  let laidOut;
  try {
    laidOut = await elk.layout(graph);
  } catch (error) {
    console.error(error && error.message ? error.message : String(error));
    process.exit(1);
  }
  const laidOutNodes = laidOut.children || [];
  const bounds = nodeBounds(laidOutNodes);
  const scale = Math.min(1, bounds.width > 0 ? maxWidth / bounds.width : 1);
  const positions = {};
  for (const node of laidOutNodes) {
    positions[node.id] = {
      x: (Number(node.x || 0) - bounds.x) * scale,
      y: Number(node.y || 0) - bounds.y,
      width: Number(node.width || 140) * scale,
      height: Number(node.height || 46)
    };
  }
  return { positions, width: bounds.width * scale, height: bounds.height };
}

function chooseColumnCount(components) {
  if (components.length <= 1) {
    return 1;
  }
  if (components.length <= 3 || laneContentWidth < 360) {
    return 2;
  }
  return 3;
}

function columnForComponent(component, columns) {
  const score = componentScore(component);
  if (columns === 1) {
    return 0;
  }
  if (columns === 2) {
    return score >= 2 ? 1 : 0;
  }
  if (score <= 0) {
    return 0;
  }
  if (score >= 2) {
    return 2;
  }
  return 1;
}

function componentScore(component) {
  let forwardIn = 0;
  let forwardOut = 0;
  let feedback = 0;
  for (const node of component) {
    const meta = crossMetaByNode.get(String(node.id));
    if (!meta) {
      continue;
    }
    forwardIn += meta.forwardIn;
    forwardOut += meta.forwardOut;
    feedback += meta.feedbackIn + meta.feedbackOut;
  }
  if (forwardIn && !forwardOut) {
    return 0;
  }
  if (forwardOut && !forwardIn) {
    return 2;
  }
  if (feedback) {
    return 2.5;
  }
  return 1;
}

function nodeBounds(items) {
  if (!items.length) {
    return { x: 0, y: 0, width: 0, height: 0 };
  }
  const minX = Math.min(...items.map((item) => Number(item.x || 0)));
  const minY = Math.min(...items.map((item) => Number(item.y || 0)));
  const maxX = Math.max(...items.map((item) => Number(item.x || 0) + Number(item.width || 0)));
  const maxY = Math.max(...items.map((item) => Number(item.y || 0) + Number(item.height || 0)));
  return { x: minX, y: minY, width: maxX - minX, height: maxY - minY };
}

function readStdin() {
  return new Promise((resolve, reject) => {
    let data = "";
    process.stdin.setEncoding("utf8");
    process.stdin.on("data", (chunk) => {
      data += chunk;
    });
    process.stdin.on("end", () => resolve(data));
    process.stdin.on("error", reject);
  });
}
