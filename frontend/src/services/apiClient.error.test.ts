import { describe, expect, it } from 'vitest';
import { messageFromApiErrorBody } from './apiClient';

describe('messageFromApiErrorBody', () => {
  it('reads FastAPI string detail', () => {
    const msg = messageFromApiErrorBody({ detail: 'LLM quota exceeded' }, 502, 'Bad Gateway');
    expect(msg).toBe('LLM quota exceeded');
  });

  it('prefers message when present', () => {
    const msg = messageFromApiErrorBody(
      { message: 'Primary', detail: 'Secondary' },
      400,
      'Bad Request',
    );
    expect(msg).toBe('Primary');
  });

  it('falls back to status line', () => {
    expect(messageFromApiErrorBody(null, 502, 'Bad Gateway')).toBe('API request failed: 502 Bad Gateway');
  });

  it('reads nested OpenAI-style error.message', () => {
    const msg = messageFromApiErrorBody(
      {
        detail:
          "Error code: 403 - {'error': {'message': 'insufficient_user_quota', 'code': 'insufficient_user_quota'}}",
      },
      502,
      'Bad Gateway',
    );
    expect(msg).toContain('insufficient_user_quota');
  });
});