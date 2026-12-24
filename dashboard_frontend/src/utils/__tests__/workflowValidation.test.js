import { describe, it, expect } from 'vitest';
import { validateWorkflowDag } from '../workflowValidation';

describe('validateWorkflowDag', () => {
  const nodes = [{ id: 'a' }, { id: 'b' }, { id: 'c' }];

  it('accepts a valid linear DAG', () => {
    const res = validateWorkflowDag(nodes, [
      { source: 'a', target: 'b' },
      { source: 'b', target: 'c' },
    ]);
    expect(res.valid).toBe(true);
    expect(res.errors).toEqual([]);
  });

  it('rejects self-loops', () => {
    const res = validateWorkflowDag(nodes, [{ source: 'a', target: 'a' }]);
    expect(res.valid).toBe(false);
    expect(res.errors[0]).toMatch(/self-loop/i);
  });

  it('rejects duplicate edges', () => {
    const res = validateWorkflowDag(nodes, [
      { source: 'a', target: 'b' },
      { source: 'a', target: 'b' },
    ]);
    expect(res.valid).toBe(false);
    expect(res.errors[0]).toMatch(/duplicate/i);
  });

  it('rejects dangling node references', () => {
    const res = validateWorkflowDag(nodes, [{ source: 'a', target: 'missing' }]);
    expect(res.valid).toBe(false);
    expect(res.errors[0]).toMatch(/missing node/i);
  });

  it('detects cycles in the workflow graph', () => {
    const res = validateWorkflowDag(nodes, [
      { source: 'a', target: 'b' },
      { source: 'b', target: 'c' },
      { source: 'c', target: 'a' },
    ]);
    expect(res.valid).toBe(false);
    expect(res.errors.some((e) => /cycle/i.test(e))).toBe(true);
  });
});
