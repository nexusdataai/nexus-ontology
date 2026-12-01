/** TokenPlus gateway provider buckets (matches backend tokenplus_model_provider). */
export type GatewayProvider = 'openai' | 'anthropic' | 'google' | 'deepseek';

export const GATEWAY_PROVIDERS: { id: GatewayProvider; label: string }[] = [
  { id: 'openai', label: 'OpenAI' },
  { id: 'anthropic', label: 'Anthropic' },
  { id: 'google', label: 'Google Gemini' },
  { id: 'deepseek', label: 'DeepSeek' },
];

export const FALLBACK_GATEWAY_MODELS_BY_PROVIDER: Record<GatewayProvider, string[]> = {
  openai: ['gpt-4o-mini', 'gpt-4o', 'gpt-5-mini', 'gpt-5.6-luna', 'gpt-5.5', 'o3'],
  anthropic: [
    'claude-sonnet-4-6',
    'claude-sonnet-4-5',
    'claude-haiku-4-5',
    'claude-opus-4-6',
    'claude-sonnet-5-5',
  ],
  google: ['gemini-2.5-flash', 'gemini-2.5-pro', 'gemini-2.5-flash-lite', 'gemini-3.5-flash'],
  deepseek: ['deepseek-v4-flash', 'deepseek-v4-pro'],
};

export function inferGatewayProvider(modelId: string): GatewayProvider {
  const id = modelId.trim().toLowerCase();
  if (id.startsWith('gpt-') || /^o\d/.test(id)) return 'openai';
  if (id.startsWith('claude-')) return 'anthropic';
  if (id.startsWith('gemini-')) return 'google';
  if (id.startsWith('deepseek')) return 'deepseek';
  return 'openai';
}