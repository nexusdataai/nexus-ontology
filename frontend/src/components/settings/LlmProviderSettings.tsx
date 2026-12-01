/**
 * Language model — single place for how Copilot and journeys call the LLM:
 * TokenPlus API (gateway) or direct vendor keys (OpenAI, Anthropic, Google).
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

type ConnectionMode = 'gateway' | 'direct';
type DirectVendor = 'openai' | 'anthropic' | 'google';

const DIRECT_VENDORS: { id: DirectVendor; label: string; modelHint: string }[] = [
  { id: 'openai', label: 'OpenAI', modelHint: 'gpt-4o-mini' },
  { id: 'anthropic', label: 'Anthropic', modelHint: 'claude-sonnet-4-20250514' },
  { id: 'google', label: 'Google Gemini', modelHint: 'gemini-2.0-flash' },
];

const LlmProviderSettings: React.FC = () => {
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [testResult, setTestResult] = useState<string | null>(null);

  const [connectionMode, setConnectionMode] = useState<ConnectionMode>('gateway');
  const [directVendor, setDirectVendor] = useState<DirectVendor>('openai');
  const [gatewayApiKey, setGatewayApiKey] = useState('');
  const [directApiKey, setDirectApiKey] = useState('');
  const [baseUrl, setBaseUrl] = useState('https://tokenplus.net/v1');
  const [chatModel, setChatModel] = useState('deepseek-v4-flash');
  const [embeddingModel, setEmbeddingModel] = useState('text-embedding-3-small');
  const [keyConfigured, setKeyConfigured] = useState(false);
  const [directKeys, setDirectKeys] = useState<Record<DirectVendor, boolean>>({
    openai: false,
    anthropic: false,
    google: false,
  });
  const [models, setModels] = useState<{ id: string; name: string }[]>([]);

  const load = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const [cfg, llmParams] = await Promise.all([
        ssmConfigService.getLlmConfig(),
        ssmConfigService.getParametersByCategory('llm').catch(() => null),
      ]);

      setKeyConfigured(cfg.api_key_configured);
      setConnectionMode((cfg.connection_mode as ConnectionMode) || 'gateway');
      setDirectVendor((cfg.direct_vendor as DirectVendor) || 'openai');
      setDirectKeys(cfg.direct_keys_configured ?? directKeys);
      setChatModel(cfg.chat_model || 'deepseek-v4-flash');
      setEmbeddingModel(cfg.embedding_model || 'text-embedding-3-small');
      setBaseUrl(cfg.base_url || 'https://tokenplus.net/v1');

      if (llmParams?.parameters) {
        const p = llmParams.parameters;
        if (p['connection-mode']?.value) setConnectionMode(p['connection-mode'].value as ConnectionMode);
        if (p['direct-vendor']?.value) setDirectVendor(p['direct-vendor'].value as DirectVendor);
        if (p['chat-model']?.value) setChatModel(p['chat-model'].value);
        if (p['base-url']?.value) setBaseUrl(p['base-url'].value);
        if (p['embedding-model']?.value) setEmbeddingModel(p['embedding-model'].value);
      }

      if ((cfg.connection_mode || 'gateway') === 'gateway') {
        const modelList = await ssmConfigService.getLlmModels().catch(() => null);
        if (modelList?.models?.length) setModels(modelList.models);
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

  useEffect(() => {
    if (connectionMode !== 'gateway') return;
    void ssmConfigService.getLlmModels().then((res) => setModels(res.models ?? [])).catch(() => {});
  }, [connectionMode, keyConfigured]);

  const refreshModels = async () => {
    try {
      const res = await ssmConfigService.getLlmModels();
      setModels(res.models ?? []);
    } catch {
      setError('Save your TokenPlus key first, then refresh models.');
    }
  };

  const handleSave = async () => {
    setSaving(true);
    setError(null);
    setSuccess(null);
    setTestResult(null);

    try {
      await Promise.all([
        ssmConfigService.updateParameter('llm', 'connection-mode', connectionMode),
        ssmConfigService.updateParameter('llm', 'gateway', 'tokenplus'),
        ssmConfigService.updateParameter('llm', 'direct-vendor', directVendor),
        ssmConfigService.updateParameter('llm', 'chat-model', chatModel.trim()),
        ssmConfigService.updateParameter('llm', 'base-url', baseUrl.trim()),
        ssmConfigService.updateParameter('llm', 'embedding-model', embeddingModel.trim()),
      ]);

      if (connectionMode === 'gateway') {
        const patch: Record<string, string> = {
          base_url: baseUrl.trim(),
          chat_model: chatModel.trim(),
        };
        if (gatewayApiKey.trim()) patch.api_key = gatewayApiKey.trim();
        await ssmConfigService.updateSecret('llm-gateway', patch);
      } else {
        const patch: Record<string, string> = {};
        if (directApiKey.trim()) patch.api_key = directApiKey.trim();
        if (Object.keys(patch).length > 0) {
          await ssmConfigService.updateSecret(`llm-direct-${directVendor}`, patch);
        }
      }

      setGatewayApiKey('');
      setDirectApiKey('');
      setKeyConfigured(true);
      setSuccess(
        'Saved. Copilot and Knowledge Processor use these settings on the next model call — no restart.',
      );
      if (connectionMode === 'gateway') await refreshModels();
      setTimeout(() => setSuccess(null), 6000);
      await load();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Save failed.');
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
      setError(err instanceof Error ? err.message : 'Connection test failed.');
    } finally {
      setTesting(false);
    }
  };

  const modelOptions =
    connectionMode === 'gateway'
      ? [...new Set([chatModel, ...models.map((m) => m.id)].filter(Boolean))]
      : [chatModel];

  const activeDirectKey = directKeys[directVendor];

  return (
    <div className="space-y-6">
      <header>
        <h2 className="text-xl font-medium tracking-tight text-foreground">Language model</h2>
        <p className="mt-1 max-w-2xl text-sm text-muted-foreground">
          Journeys, Copilot, and the Knowledge Processor read these defaults. API keys are not shown on
          the Secrets page — only here. GitHub, Webex, and platform keys stay under Secrets.
        </p>
      </header>

      {keyConfigured ? (
        <StatusPill tone="success">API key on file for current mode</StatusPill>
      ) : (
        <StatusPill tone="warning">No API key for current mode</StatusPill>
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
          <Field label="How to connect" hint="Gateway = TokenPlus today; direct = your vendor account">
            <Select value={connectionMode} onValueChange={(v) => setConnectionMode(v as ConnectionMode)}>
              <SelectTrigger className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="gateway">TokenPlus API (gateway)</SelectItem>
                <SelectItem value="direct">Direct vendor API</SelectItem>
              </SelectContent>
            </Select>
          </Field>

          {connectionMode === 'gateway' ? (
            <>
              <Field label="TokenPlus API key" hint="Leave blank to keep the stored key">
                <Input
                  type="password"
                  autoComplete="off"
                  value={gatewayApiKey}
                  onChange={(e) => setGatewayApiKey(e.target.value)}
                  placeholder={keyConfigured ? '••••••••' : 'sk-…'}
                  className="font-mono"
                />
              </Field>
              <Field label="Base URL">
                <Input value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} className="font-mono text-sm" />
              </Field>
              <Field label="Chat model">
                <div className="flex gap-2">
                  <Select value={chatModel} onValueChange={setChatModel}>
                    <SelectTrigger className="min-w-0 flex-1">
                      <SelectValue placeholder="Select model" />
                    </SelectTrigger>
                    <SelectContent>
                      {modelOptions.map((id) => (
                        <SelectItem key={id} value={id}>
                          {models.find((m) => m.id === id)?.name ?? id}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                  <Button type="button" variant="outline" size="icon" onClick={() => void refreshModels()} title="Refresh models">
                    <Icon name="refresh" className="h-4 w-4" />
                  </Button>
                </div>
                <Input
                  className="mt-2 font-mono text-sm"
                  value={chatModel}
                  onChange={(e) => setChatModel(e.target.value)}
                  placeholder="Or type a model id"
                />
              </Field>
            </>
          ) : (
            <>
              <Field label="Vendor">
                <Select value={directVendor} onValueChange={(v) => setDirectVendor(v as DirectVendor)}>
                  <SelectTrigger className="w-full">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {DIRECT_VENDORS.map((v) => (
                      <SelectItem key={v.id} value={v.id}>
                        {v.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </Field>
              <Field
                label={`${DIRECT_VENDORS.find((v) => v.id === directVendor)?.label ?? 'Vendor'} API key`}
                hint={
                  activeDirectKey
                    ? 'Leave blank to keep the stored key'
                    : 'Required before journeys can call the model'
                }
              >
                <Input
                  type="password"
                  autoComplete="off"
                  value={directApiKey}
                  onChange={(e) => setDirectApiKey(e.target.value)}
                  placeholder={activeDirectKey ? '••••••••' : 'Paste API key'}
                  className="font-mono"
                />
              </Field>
              <Field
                label="Chat model"
                hint={`e.g. ${DIRECT_VENDORS.find((v) => v.id === directVendor)?.modelHint}`}
              >
                <Input value={chatModel} onChange={(e) => setChatModel(e.target.value)} className="font-mono text-sm" />
              </Field>
            </>
          )}

          <Field label="Embedding model" hint="Knowledge Processor indexing (RAG)">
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
            <Button
              type="button"
              variant="outline"
              onClick={() => void handleTest()}
              disabled={testing || (!keyConfigured && !gatewayApiKey.trim() && !directApiKey.trim())}
            >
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