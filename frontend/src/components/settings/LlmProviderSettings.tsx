/**
 * Language model (TokenPlus / OpenAI-compatible) — one place to set provider,
 * API key, base URL, and chat model. Saves to Secrets + SSM; effective on the
 * next LLM call without a backend restart.
 */

import React, { useCallback, useEffect, useState } from 'react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { Icon } from '@/components/ds/Icon';
import { Field, InlineError, StatusPill } from '@/components/ds/kit';
import { cn } from '@/lib/utils';
import { ssmConfigService } from '@/services/ssmConfigService';

const PROVIDERS = [
  { id: 'tokenplus', label: 'TokenPlus', defaultBase: 'https://tokenplus.net/v1' },
  { id: 'openai', label: 'OpenAI', defaultBase: 'https://api.openai.com/v1' },
  { id: 'custom', label: 'Other OpenAI-compatible', defaultBase: '' },
] as const;

const LlmProviderSettings: React.FC = () => {
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [testResult, setTestResult] = useState<string | null>(null);

  const [provider, setProvider] = useState('tokenplus');
  const [apiKey, setApiKey] = useState('');
  const [baseUrl, setBaseUrl] = useState('https://tokenplus.net/v1');
  const [chatModel, setChatModel] = useState('deepseek-v4-flash');
  const [embeddingModel, setEmbeddingModel] = useState('text-embedding-3-small');
  const [keyConfigured, setKeyConfigured] = useState(false);
  const [models, setModels] = useState<{ id: string; name: string }[]>([]);

  const load = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const [cfg, llmParams, modelList] = await Promise.all([
        ssmConfigService.getLlmConfig(),
        ssmConfigService.getParametersByCategory('llm').catch(() => null),
        ssmConfigService.getLlmModels().catch(() => null),
      ]);

      setKeyConfigured(cfg.api_key_configured);
      setProvider(cfg.provider || 'tokenplus');
      setChatModel(cfg.chat_model || 'deepseek-v4-flash');
      setEmbeddingModel(cfg.embedding_model || 'text-embedding-3-small');
      setBaseUrl(cfg.base_url || 'https://tokenplus.net/v1');

      if (llmParams?.parameters) {
        const p = llmParams.parameters;
        if (p.provider?.value) setProvider(p.provider.value);
        if (p['chat-model']?.value) setChatModel(p['chat-model'].value);
        if (p['base-url']?.value) setBaseUrl(p['base-url'].value);
        if (p['embedding-model']?.value) setEmbeddingModel(p['embedding-model'].value);
      }

      if (modelList?.models?.length) {
        setModels(modelList.models);
        if (modelList.selected_model) setChatModel(modelList.selected_model);
      }
    } catch (err) {
      console.error(err);
      setError('Could not load language model settings.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const onProviderChange = (next: string) => {
    setProvider(next);
    const def = PROVIDERS.find((p) => p.id === next);
    if (def?.defaultBase) setBaseUrl(def.defaultBase);
  };

  const refreshModels = async () => {
    try {
      const res = await ssmConfigService.getLlmModels();
      setModels(res.models ?? []);
    } catch {
      setError('Could not refresh models — check the API key and base URL, then save and try again.');
    }
  };

  const handleSave = async () => {
    setSaving(true);
    setError(null);
    setSuccess(null);
    setTestResult(null);

    try {
      const secretPatch: Record<string, string> = {
        base_url: baseUrl.trim(),
        chat_model: chatModel.trim(),
      };
      if (apiKey.trim()) {
        secretPatch.api_key = apiKey.trim();
      }

      await ssmConfigService.updateSecret('llm-provider', secretPatch);

      await Promise.all([
        ssmConfigService.updateParameter('llm', 'provider', provider),
        ssmConfigService.updateParameter('llm', 'chat-model', chatModel.trim()),
        ssmConfigService.updateParameter('llm', 'base-url', baseUrl.trim()),
        ssmConfigService.updateParameter('llm', 'embedding-model', embeddingModel.trim()),
      ]);

      setApiKey('');
      setKeyConfigured(true);
      setSuccess('Language model settings saved. The next Copilot or Knowledge Processor call will use them.');
      await refreshModels();
      setTimeout(() => setSuccess(null), 5000);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Save failed.';
      setError(msg);
    } finally {
      setSaving(false);
    }
  };

  const handleTest = async () => {
    setTesting(true);
    setError(null);
    setTestResult(null);
    try {
      const res = await ssmConfigService.testLlmConnection();
      setTestResult(res.reply || 'Connected.');
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Connection test failed.';
      setError(msg);
    } finally {
      setTesting(false);
    }
  };

  const modelOptions = [...new Set([chatModel, ...models.map((m) => m.id)].filter(Boolean))];

  return (
    <div className="space-y-6">
      <header>
        <h2 className="text-xl font-medium tracking-tight text-foreground">Language model</h2>
        <p className="mt-1 max-w-2xl text-sm text-muted-foreground">
          Connect TokenPlus or any OpenAI-compatible API for Copilot, agents, and the Knowledge Processor.
          Changing the API key takes effect on the next model call — no restart required.
        </p>
      </header>

      {keyConfigured ? (
        <StatusPill tone="success">API key on file</StatusPill>
      ) : (
        <StatusPill tone="warning">No API key yet</StatusPill>
      )}

      {error && <InlineError onRetry={load}>{error}</InlineError>}
      {success && (
        <p role="status" className="flex items-center gap-2 text-sm text-foreground">
          <Icon name="check-circle" className="h-4 w-4 text-success" />
          {success}
        </p>
      )}

      {loading ? (
        <p className="text-sm text-muted-foreground">Loading…</p>
      ) : (
        <div className="max-w-xl space-y-5">
          <Field label="Provider" hint="TokenPlus uses base URL ending in /v1">
            <Select value={provider} onValueChange={onProviderChange}>
              <SelectTrigger className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {PROVIDERS.map((p) => (
                  <SelectItem key={p.id} value={p.id}>
                    {p.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </Field>

          <Field
            label="API key"
            hint={keyConfigured ? 'Leave blank to keep the current key; enter a new value to rotate.' : 'Your TokenPlus sk-… key'}
          >
            <Input
              type="password"
              autoComplete="off"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder={keyConfigured ? '•••••••• (unchanged)' : 'sk-…'}
              className="font-mono"
            />
          </Field>

          <Field label="Base URL" hint="OpenAI SDK format, e.g. https://tokenplus.net/v1">
            <Input value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} className="font-mono text-sm" />
          </Field>

          <Field label="Chat model">
            <div className="flex gap-2">
              <Select value={chatModel} onValueChange={setChatModel}>
                <SelectTrigger className="min-w-0 flex-1">
                  <SelectValue placeholder="Select model" />
                </SelectTrigger>
                <SelectContent>
                  {modelOptions.map((id) => {
                    const label = models.find((m) => m.id === id)?.name ?? id;
                    return (
                      <SelectItem key={id} value={id}>
                        {label}
                      </SelectItem>
                    );
                  })}
                </SelectContent>
              </Select>
              <Button type="button" variant="outline" size="icon" onClick={() => void refreshModels()} title="Refresh models">
                <Icon name="refresh" className={cn('h-4 w-4')} />
              </Button>
            </div>
            <Input
              className="mt-2 font-mono text-sm"
              value={chatModel}
              onChange={(e) => setChatModel(e.target.value)}
              placeholder="Or type a model id"
            />
          </Field>

          <Field label="Embedding model" hint="Used when building the knowledge index (RAG)">
            <Input
              value={embeddingModel}
              onChange={(e) => setEmbeddingModel(e.target.value)}
              className="font-mono text-sm"
            />
          </Field>

          <div className="flex flex-wrap gap-2 pt-2">
            <Button type="button" onClick={() => void handleSave()} disabled={saving}>
              {saving ? 'Saving…' : 'Save'}
            </Button>
            <Button type="button" variant="outline" onClick={() => void handleTest()} disabled={testing || (!keyConfigured && !apiKey.trim())}>
              {testing ? 'Testing…' : 'Test connection'}
            </Button>
          </div>

          {testResult && (
            <p className="text-sm text-muted-foreground">
              Test reply: <span className="font-mono text-foreground">{testResult}</span>
            </p>
          )}
        </div>
      )}
    </div>
  );
};

export default LlmProviderSettings;