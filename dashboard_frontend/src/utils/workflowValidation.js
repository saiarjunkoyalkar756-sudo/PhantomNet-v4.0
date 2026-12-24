/**
 * Pure DAG validation utilities for Workflow Builder.
 * Checks self-loops, duplicate edges, dangling node references, and cycles (Kahn's algorithm).
 */

export function validateWorkflowDag(nodes, edges) {
  const errors = [];
  const nodeIds = new Set((nodes || []).map((n) => n.id));
  const seenEdges = new Set();
  const inDegree = new Map();
  const adj = new Map();

  for (const id of nodeIds) {
    inDegree.set(id, 0);
    adj.set(id, []);
  }

  for (const edge of edges || []) {
    if (!edge?.source || !edge?.target) {
      errors.push('Edge is missing a source or target node.');
      continue;
    }
    if (edge.source === edge.target) {
      errors.push(`Self-loop detected on node "${edge.source}".`);
      continue;
    }
    if (!nodeIds.has(edge.source) || !nodeIds.has(edge.target)) {
      errors.push(`Edge "${edge.source} → ${edge.target}" references a missing node.`);
      continue;
    }
    const key = `${edge.source}->${edge.target}`;
    if (seenEdges.has(key)) {
      errors.push(`Duplicate edge detected between "${edge.source}" and "${edge.target}".`);
      continue;
    }
    seenEdges.add(key);
    adj.get(edge.source).push(edge.target);
    inDegree.set(edge.target, (inDegree.get(edge.target) || 0) + 1);
  }

  // Kahn's topological sort for cycle detection
  const queue = [];
  for (const [id, deg] of inDegree.entries()) {
    if (deg === 0) queue.push(id);
  }
  let visited = 0;
  while (queue.length > 0) {
    const curr = queue.shift();
    visited += 1;
    for (const nxt of adj.get(curr) || []) {
      const nextDeg = (inDegree.get(nxt) || 0) - 1;
      inDegree.set(nxt, nextDeg);
      if (nextDeg === 0) queue.push(nxt);
    }
  }
  if (visited < nodeIds.size) {
    errors.push('Workflow contains a cycle. Remove circular dependencies to form a valid DAG.');
  }

  return { valid: errors.length === 0, errors };
}
