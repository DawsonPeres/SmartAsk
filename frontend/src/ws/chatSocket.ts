/** WebSocket 封装：连接管理、自动重连、事件分发、请求 id 关联、发送协议消息。 */
import type { WsEnvelope, WsServerType } from '@/types/chat'

type Handler = (env: WsEnvelope) => void

export class ChatSocket {
  private ws: WebSocket | null = null
  private conversationId: string
  private handlers = new Map<string, Handler[]>()
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null
  private heartbeatTimer: ReturnType<typeof setInterval> | null = null
  private manualClosed = false
  private reconnectAttempts = 0
  private url: string

  constructor(conversationId: string) {
    this.conversationId = conversationId
    const base = (import.meta.env.VITE_WS_BASE as string) || ''
    const proto = window.location.protocol === 'https:' ? 'wss' : 'ws'
    // 同源：开发时经 Vite proxy (ws:true) 转发；生产由 nginx 反代
    this.url = `${base}${proto}://${window.location.host}/microapp/api/qa_agent/v1/chat/ws/${conversationId}`
  }

  connect() {
    this.manualClosed = false
    try {
      this.ws = new WebSocket(this.url)
    } catch (e) {
      console.error('[chat-ws] 连接失败', e)
      this.scheduleReconnect()
      return
    }
    this.ws.onopen = () => {
      this.reconnectAttempts = 0
      this.startHeartbeat()
    }
    this.ws.onmessage = (ev) => {
      try {
        const env = JSON.parse(ev.data as string) as WsEnvelope
        this.dispatch(env.type as WsServerType, env)
      } catch (e) {
        console.error('[chat-ws] 消息解析失败', e)
      }
    }
    this.ws.onerror = (ev) => {
      console.error('[chat-ws] 连接错误', ev)
    }
    this.ws.onclose = () => {
      this.stopHeartbeat()
      if (!this.manualClosed) this.scheduleReconnect()
    }
  }

  private scheduleReconnect() {
    if (this.reconnectTimer || this.manualClosed) return
    const delay = Math.min(5000, 1000 * (2 ** this.reconnectAttempts))
    this.reconnectAttempts++
    this.reconnectTimer = setTimeout(() => {
      this.reconnectTimer = null
      this.connect()
    }, delay)
  }

  private startHeartbeat() {
    this.stopHeartbeat()
    this.heartbeatTimer = setInterval(() => {
      if (this.ws && this.ws.readyState === WebSocket.OPEN) {
        // 空 ping：仅用于检测连接活性（服务端忽略未知类型）
        try { this.ws.send(JSON.stringify({ type: 'chat_stop', data: {} })) } catch (e) { /* ignore */ }
      }
    }, 30000)
  }

  private stopHeartbeat() {
    if (this.heartbeatTimer) {
      clearInterval(this.heartbeatTimer)
      this.heartbeatTimer = null
    }
  }

  on(type: WsServerType, handler: Handler) {
    const list = this.handlers.get(type) || []
    list.push(handler)
    this.handlers.set(type, list)
  }

  off(type: WsServerType, handler: Handler) {
    const list = this.handlers.get(type) || []
    this.handlers.set(type, list.filter((h) => h !== handler))
  }

  private dispatch(type: WsServerType, env: WsEnvelope) {
    const list = this.handlers.get(type) || []
    list.forEach((h) => {
      try { h(env) } catch (e) { console.error('[chat-ws] 处理器异常', e) }
    })
  }

  send(type: string, data: unknown, requestId?: string) {
    if (!this.ws || this.ws.readyState !== WebSocket.OPEN) {
      console.warn('[chat-ws] 连接未就绪，消息未发送', type)
      return false
    }
    const env: WsEnvelope = { type: type as WsServerType, request_id: requestId || null, data: data as never }
    this.ws.send(JSON.stringify(env))
    return true
  }

  close() {
    this.manualClosed = true
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer)
      this.reconnectTimer = null
    }
    this.stopHeartbeat()
    if (this.ws) {
      this.ws.onclose = null
      this.ws.close()
      this.ws = null
    }
    this.handlers.clear()
  }
}
