import { describe, expect, it } from 'vitest';
import {
  buildInvestigationPath,
  mergeInvestigationSearchParams,
  readInvestigationContext,
} from '../investigationContext';

describe('investigationContext', () => {
  it('reads valid canonical identifiers and flags invalid ones', () => {
    const ok = readInvestigationContext(
      new URLSearchParams('investigation_id=inv-123&report_id=rpt-v06-abc&evidence_id=ev:1&source=overview'),
    );
    expect(ok).toEqual({
      investigationId: 'inv-123',
      reportId: 'rpt-v06-abc',
      evidenceId: 'ev:1',
      source: 'overview',
      hasInvalid: false,
    });

    const bad = readInvestigationContext(new URLSearchParams('report_id=<script>alert(1)</script>'));
    expect(bad.reportId).toBe('');
    expect(bad.hasInvalid).toBe(true);
  });

  it('builds safe deep-link paths omitting empty and unsafe values', () => {
    expect(
      buildInvestigationPath('/investigations', {
        investigationId: 'inv-1',
        reportId: 'rpt-1',
        evidenceId: '',
        source: 'overview',
      }),
    ).toBe('/investigations?investigation_id=inv-1&report_id=rpt-1&source=overview');

    expect(buildInvestigationPath('/evidence', { reportId: 'bad value with spaces' })).toBe('/evidence');
  });

  it('merges and clears search params cleanly', () => {
    const merged = mergeInvestigationSearchParams(
      new URLSearchParams('investigation_id=inv-1&report_id=rpt-1&tab=qa'),
      { reportId: 'rpt-2', evidenceId: '' },
    );
    expect(merged.get('investigation_id')).toBe('inv-1');
    expect(merged.get('report_id')).toBe('rpt-2');
    expect(merged.get('evidence_id')).toBeNull();
    expect(merged.get('tab')).toBe('qa');
  });
});
