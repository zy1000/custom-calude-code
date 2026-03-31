/**
 * OpenAI-compatible adapter for Claude Code.
 *
 * Translates Anthropic SDK requests/responses to OpenAI chat-completions format
 * via a custom fetch function injected into the Anthropic client.
 *
 * Config is read from <project-root>/model-config.json.
 */

import { readFileSync, existsSync } from 'fs'
import { join, dirname } from 'path'
import { fileURLToPath } from 'url'

const __filename = fileURLToPath(import.meta.url)
const __dirname = dirname(__filename)
const PROJECT_ROOT = join(__dirname, '..', '..')

// ---------------------------------------------------------------------------
// Config
// ---------------------------------------------------------------------------

export interface ModelConfig {
  provider: 'openai'
  apiKey: string
  baseUrl: string
  model: string
  enabled: boolean
}

let _config: ModelConfig | null | undefined

export function loadModelConfig(): ModelConfig | null {
  if (_config !== undefined) return _config

  const configPath = join(PROJECT_ROOT, 'model-config.json')
  if (!existsSync(configPath)) {
    _config = null
    return null
  }

  try {
    const raw = readFileSync(configPath, 'utf-8')
    const parsed = JSON.parse(raw) as ModelConfig
    if (!parsed.enabled || !parsed.apiKey || !parsed.baseUrl || !parsed.model) {
      _config = null
      return null
    }
    _config = parsed
    return parsed
  } catch {
    _config = null
    return null
  }
}

export function isOpenAIMode(): boolean {
  return loadModelConfig() !== null
}

// ---------------------------------------------------------------------------
// Request conversion  (Anthropic → OpenAI)
// ---------------------------------------------------------------------------

function convertSystemPrompt(system: unknown): Array<{ role: string; content: string }> {
  if (!system) return []

  if (typeof system === 'string') {
    return [{ role: 'system', content: system }]
  }

  if (Array.isArray(system)) {
    const text = (system as Array<{ type?: string; text?: string }>)
      .filter(b => b.type === 'text')
      .map(b => b.text ?? '')
      .join('\n')
    if (text) return [{ role: 'system', content: text }]
  }

  return []
}

function extractTextFromContent(content: unknown): string {
  if (typeof content === 'string') return content
  if (Array.isArray(content)) {
    return (content as Array<{ type?: string; text?: string }>)
      .filter(b => b.type === 'text')
      .map(b => b.text ?? '')
      .join('')
  }
  return ''
}

function convertMessages(messages: unknown[]): unknown[] {
  const result: unknown[] = []

  for (const msg of messages as Array<{ role: string; content: unknown }>) {
    if (msg.role === 'user') {
      if (Array.isArray(msg.content)) {
        const blocks = msg.content as Array<Record<string, unknown>>
        const toolResults = blocks.filter(b => b.type === 'tool_result')
        const textBlocks = blocks.filter(b => b.type === 'text')
        const imageBlocks = blocks.filter(b => b.type === 'image')

        for (const tr of toolResults) {
          result.push({
            role: 'tool',
            tool_call_id: tr.tool_use_id,
            content: extractTextFromContent(tr.content) || '',
          })
        }

        if (textBlocks.length > 0 || imageBlocks.length > 0) {
          const parts: unknown[] = []
          for (const tb of textBlocks) {
            parts.push({ type: 'text', text: tb.text })
          }
          for (const ib of imageBlocks) {
            const src = ib.source as Record<string, unknown> | undefined
            if (src?.type === 'base64') {
              parts.push({
                type: 'image_url',
                image_url: { url: `data:${src.media_type};base64,${src.data}` },
              })
            }
          }
          if (parts.length === 1 && (parts[0] as Record<string, unknown>).type === 'text') {
            result.push({ role: 'user', content: (parts[0] as Record<string, unknown>).text })
          } else if (parts.length > 0) {
            result.push({ role: 'user', content: parts })
          }
        }

        if (toolResults.length === 0 && textBlocks.length === 0 && imageBlocks.length === 0) {
          result.push({ role: 'user', content: extractTextFromContent(msg.content) || '' })
        }
      } else {
        result.push({ role: 'user', content: typeof msg.content === 'string' ? msg.content : '' })
      }
    } else if (msg.role === 'assistant') {
      if (Array.isArray(msg.content)) {
        const blocks = msg.content as Array<Record<string, unknown>>
        const textParts = blocks.filter(b => b.type === 'text').map(b => b.text as string).join('')
        const toolCalls = blocks
          .filter(b => b.type === 'tool_use')
          .map(b => ({
            id: b.id as string,
            type: 'function' as const,
            function: {
              name: b.name as string,
              arguments: typeof b.input === 'string' ? b.input : JSON.stringify(b.input),
            },
          }))

        const assistantMsg: Record<string, unknown> = { role: 'assistant' }
        if (textParts) assistantMsg.content = textParts
        if (toolCalls.length > 0) assistantMsg.tool_calls = toolCalls
        if (!textParts && toolCalls.length === 0) assistantMsg.content = ''
        result.push(assistantMsg)
      } else {
        result.push({ role: 'assistant', content: typeof msg.content === 'string' ? msg.content : '' })
      }
    }
  }

  return result
}

function convertTools(tools: unknown[] | undefined): unknown[] | undefined {
  if (!tools || tools.length === 0) return undefined

  return (tools as Array<Record<string, unknown>>).map(tool => ({
    type: 'function',
    function: {
      name: tool.name,
      description: tool.description || '',
      parameters: tool.input_schema || { type: 'object', properties: {} },
    },
  }))
}

function convertToolChoice(tc: unknown): unknown {
  if (!tc) return undefined
  if (typeof tc === 'string') return tc

  const obj = tc as Record<string, unknown>
  switch (obj.type) {
    case 'auto':
      return 'auto'
    case 'any':
      return 'required'
    case 'tool':
      return { type: 'function', function: { name: obj.name } }
    default:
      return 'auto'
  }
}

function anthropicToOpenAI(body: Record<string, unknown>, config: ModelConfig): Record<string, unknown> {
  const out: Record<string, unknown> = {
    model: config.model,
    stream: body.stream ?? false,
  }

  const systemMsgs = convertSystemPrompt(body.system)
  const contentMsgs = convertMessages((body.messages as unknown[]) || [])
  out.messages = [...systemMsgs, ...contentMsgs]

  if (body.max_tokens) out.max_tokens = body.max_tokens
  if (body.temperature !== undefined) out.temperature = body.temperature
  if (body.top_p !== undefined) out.top_p = body.top_p

  const tools = convertTools(body.tools as unknown[] | undefined)
  if (tools) out.tools = tools

  const toolChoice = convertToolChoice(body.tool_choice)
  if (toolChoice) out.tool_choice = toolChoice

  if (body.stream) {
    out.stream_options = { include_usage: true }
  }

  return out
}

// ---------------------------------------------------------------------------
// Response conversion  (OpenAI → Anthropic)
// ---------------------------------------------------------------------------

function convertFinishReason(reason: string | null | undefined): string | null {
  switch (reason) {
    case 'stop':
      return 'end_turn'
    case 'tool_calls':
      return 'tool_use'
    case 'length':
      return 'max_tokens'
    default:
      return reason ?? 'end_turn'
  }
}

function openAIToAnthropic(data: Record<string, unknown>, model: string): Record<string, unknown> {
  const choices = data.choices as Array<Record<string, unknown>> | undefined
  const choice = choices?.[0]
  const message = choice?.message as Record<string, unknown> | undefined
  const usage = data.usage as Record<string, number> | undefined

  const content: unknown[] = []
  if (message?.content) {
    content.push({ type: 'text', text: message.content })
  }
  if (Array.isArray(message?.tool_calls)) {
    for (const tc of message.tool_calls as Array<Record<string, unknown>>) {
      const fn = tc.function as Record<string, unknown>
      let input: unknown = {}
      try {
        input = JSON.parse(fn.arguments as string)
      } catch { /* keep empty object */ }
      content.push({ type: 'tool_use', id: tc.id, name: fn.name, input })
    }
  }

  return {
    id: (data.id as string) || `msg_${Date.now()}`,
    type: 'message',
    role: 'assistant',
    content,
    model,
    stop_reason: convertFinishReason(choice?.finish_reason as string | null),
    stop_sequence: null,
    usage: {
      input_tokens: usage?.prompt_tokens ?? 0,
      output_tokens: usage?.completion_tokens ?? 0,
      cache_creation_input_tokens: 0,
      cache_read_input_tokens: 0,
    },
  }
}

// ---------------------------------------------------------------------------
// Streaming SSE conversion  (OpenAI SSE → Anthropic SSE)
// ---------------------------------------------------------------------------

function formatSSE(event: string, data: unknown): string {
  return `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`
}

function createAnthropicSSEFromOpenAI(
  openaiBody: ReadableStream<Uint8Array>,
  model: string,
): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder()
  const decoder = new TextDecoder()

  let hasStarted = false
  let hasTextBlock = false
  const currentToolCalls = new Map<number, { id: string; name: string; arguments: string }>()
  let inputTokens = 0
  let outputTokens = 0
  let lastFinishReason: string | null = null

  function emitCloseEvents(controller: ReadableStreamDefaultController<Uint8Array>) {
    if (hasTextBlock) {
      controller.enqueue(encoder.encode(formatSSE('content_block_stop', { type: 'content_block_stop', index: 0 })))
    }
    for (const [idx] of currentToolCalls) {
      controller.enqueue(
        encoder.encode(
          formatSSE('content_block_stop', { type: 'content_block_stop', index: idx + (hasTextBlock ? 1 : 0) }),
        ),
      )
    }
    const stopReason = currentToolCalls.size > 0 ? 'tool_use' : convertFinishReason(lastFinishReason)
    controller.enqueue(
      encoder.encode(
        formatSSE('message_delta', {
          type: 'message_delta',
          delta: { stop_reason: stopReason, stop_sequence: null },
          usage: { output_tokens: outputTokens },
        }),
      ),
    )
    controller.enqueue(encoder.encode(formatSSE('message_stop', { type: 'message_stop' })))
  }

  return new ReadableStream<Uint8Array>({
    async start(controller) {
      const reader = openaiBody.getReader()
      let buffer = ''

      try {
        // eslint-disable-next-line no-constant-condition
        while (true) {
          const { done, value } = await reader.read()
          if (done) break

          buffer += decoder.decode(value, { stream: true })
          const lines = buffer.split('\n')
          buffer = lines.pop() || ''

          for (const line of lines) {
            const trimmed = line.trim()
            if (!trimmed.startsWith('data: ')) continue
            const payload = trimmed.slice(6)

            if (payload === '[DONE]') {
              if (hasStarted) emitCloseEvents(controller)
              controller.close()
              return
            }

            let chunk: Record<string, unknown>
            try {
              chunk = JSON.parse(payload)
            } catch {
              continue
            }

            const choices = chunk.choices as Array<Record<string, unknown>> | undefined
            const choice = choices?.[0]
            const delta = choice?.delta as Record<string, unknown> | undefined

            // Emit message_start on first chunk
            if (!hasStarted) {
              hasStarted = true
              controller.enqueue(
                encoder.encode(
                  formatSSE('message_start', {
                    type: 'message_start',
                    message: {
                      id: (chunk.id as string) || `msg_${Date.now()}`,
                      type: 'message',
                      role: 'assistant',
                      content: [],
                      model,
                      stop_reason: null,
                      stop_sequence: null,
                      usage: { input_tokens: inputTokens, output_tokens: 0 },
                    },
                  }),
                ),
              )
            }

            // Text content
            if (delta?.content != null) {
              const text = delta.content as string
              if (!hasTextBlock) {
                hasTextBlock = true
                controller.enqueue(
                  encoder.encode(
                    formatSSE('content_block_start', {
                      type: 'content_block_start',
                      index: 0,
                      content_block: { type: 'text', text: '' },
                    }),
                  ),
                )
              }
              if (text) {
                controller.enqueue(
                  encoder.encode(
                    formatSSE('content_block_delta', {
                      type: 'content_block_delta',
                      index: 0,
                      delta: { type: 'text_delta', text },
                    }),
                  ),
                )
              }
            }

            // Tool calls
            if (delta?.tool_calls) {
              for (const tc of delta.tool_calls as Array<Record<string, unknown>>) {
                const tcIndex = (tc.index as number) ?? 0
                const fn = tc.function as Record<string, unknown> | undefined

                if (!currentToolCalls.has(tcIndex)) {
                  if (hasTextBlock && currentToolCalls.size === 0) {
                    controller.enqueue(
                      encoder.encode(
                        formatSSE('content_block_stop', { type: 'content_block_stop', index: 0 }),
                      ),
                    )
                  }
                  const blockIdx = tcIndex + (hasTextBlock ? 1 : 0)
                  const toolId = (tc.id as string) || `toolu_${Date.now()}_${tcIndex}`
                  const toolName = (fn?.name as string) || ''
                  currentToolCalls.set(tcIndex, { id: toolId, name: toolName, arguments: '' })

                  controller.enqueue(
                    encoder.encode(
                      formatSSE('content_block_start', {
                        type: 'content_block_start',
                        index: blockIdx,
                        content_block: { type: 'tool_use', id: toolId, name: toolName, input: {} },
                      }),
                    ),
                  )
                }

                if (fn?.arguments) {
                  const existing = currentToolCalls.get(tcIndex)!
                  existing.arguments += fn.arguments as string
                  const blockIdx = tcIndex + (hasTextBlock ? 1 : 0)
                  controller.enqueue(
                    encoder.encode(
                      formatSSE('content_block_delta', {
                        type: 'content_block_delta',
                        index: blockIdx,
                        delta: { type: 'input_json_delta', partial_json: fn.arguments as string },
                      }),
                    ),
                  )
                }
              }
            }

            // Usage from stream_options: include_usage
            if (chunk.usage) {
              const u = chunk.usage as Record<string, number>
              inputTokens = u.prompt_tokens ?? inputTokens
              outputTokens = u.completion_tokens ?? outputTokens
            }

            if (choice?.finish_reason) {
              lastFinishReason = choice.finish_reason as string
            }
          }
        }

        // Stream ended without [DONE] — close gracefully
        if (hasStarted) emitCloseEvents(controller)
        controller.close()
      } catch (err) {
        controller.error(err)
      }
    },
  })
}

// ---------------------------------------------------------------------------
// Custom fetch factory
// ---------------------------------------------------------------------------

export function createOpenAIFetch(config: ModelConfig): typeof globalThis.fetch {
  return async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const url = typeof input === 'string' ? input : input instanceof URL ? input.toString() : input.url

    // Only intercept POST /messages (the core chat API). Other SDK requests
    // (token counting, model list, etc.) get a harmless stub.
    if (!url.includes('/messages') || init?.method?.toUpperCase() !== 'POST') {
      return new Response(JSON.stringify({ tokens: 0 }), {
        status: 200,
        headers: { 'Content-Type': 'application/json', 'x-request-id': `req_${Date.now()}` },
      })
    }

    try {
      const anthropicBody = JSON.parse((init?.body as string) || '{}') as Record<string, unknown>
      const openaiBody = anthropicToOpenAI(anthropicBody, config)

      const baseUrl = config.baseUrl.replace(/\/+$/, '')
      const openaiUrl = `${baseUrl}/chat/completions`

      const fetchHeaders: Record<string, string> = {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${config.apiKey}`,
      }

      const response = await globalThis.fetch(openaiUrl, {
        method: 'POST',
        headers: fetchHeaders,
        body: JSON.stringify(openaiBody),
        signal: init?.signal,
      })

      if (!response.ok) {
        const errorBody = await response.text()
        let errorMsg: string
        try {
          const ej = JSON.parse(errorBody)
          errorMsg = ej?.error?.message || `OpenAI API error: ${response.status}`
        } catch {
          errorMsg = errorBody || `OpenAI API error: ${response.status}`
        }

        return new Response(
          JSON.stringify({ type: 'error', error: { type: 'api_error', message: errorMsg } }),
          {
            status: response.status,
            headers: {
              'Content-Type': 'application/json',
              'x-request-id': response.headers.get('x-request-id') || `req_${Date.now()}`,
            },
          },
        )
      }

      if (anthropicBody.stream) {
        const anthropicStream = createAnthropicSSEFromOpenAI(response.body!, config.model)
        return new Response(anthropicStream, {
          status: 200,
          headers: {
            'Content-Type': 'text/event-stream',
            'x-request-id': response.headers.get('x-request-id') || `req_${Date.now()}`,
          },
        })
      }

      // Non-streaming
      const openaiData = (await response.json()) as Record<string, unknown>
      const anthropicData = openAIToAnthropic(openaiData, config.model)
      return new Response(JSON.stringify(anthropicData), {
        status: 200,
        headers: {
          'Content-Type': 'application/json',
          'x-request-id': response.headers.get('x-request-id') || `req_${Date.now()}`,
        },
      })
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'OpenAI adapter error'
      return new Response(
        JSON.stringify({ type: 'error', error: { type: 'api_error', message } }),
        {
          status: 500,
          headers: { 'Content-Type': 'application/json', 'x-request-id': `req_${Date.now()}` },
        },
      )
    }
  }
}
