import { useCallback, useEffect, useRef, useState } from "react";
import { getConversation, sendStudentChat } from "../studentApi";
import { MIN_MESSAGE_CHARS } from "../config";

export interface Message {
  role: "user" | "assistant";
  content: string;
  sources?: string[];
  /** Added by the CV reviewer: shown in the thread but never re-sent as a chat question. */
  fromReview?: boolean;
}

/**
 * Chat state for the signed-in student. The server stores every conversation against the
 * student's account and builds the AI context from those stored messages, so the browser
 * only sends the new question and the conversation id.
 */
export function useChat() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const messagesRef = useRef<Message[]>([]);
  const loadingRef = useRef(false);
  const controllerRef = useRef<AbortController | null>(null);
  const conversationIdRef = useRef<number | null>(null);

  const commit = useCallback((next: Message[]) => {
    messagesRef.current = next;
    setMessages(next);
  }, []);

  useEffect(() => {
    return () => controllerRef.current?.abort();
  }, []);

  const run = useCallback(
    async (text: string, base: Message[], regenerate: boolean) => {
      const withUser: Message[] = [...base, { role: "user", content: text }];
      commit(withUser);
      setError(null);
      loadingRef.current = true;
      setLoading(true);

      const controller = new AbortController();
      controllerRef.current = controller;

      try {
        const reply = await sendStudentChat(text, conversationIdRef.current, controller.signal, regenerate);
        if (controllerRef.current !== controller) return;
        conversationIdRef.current = reply.conversation_id;
        commit([...withUser, { role: "assistant", content: reply.reply, sources: reply.sources }]);
      } catch (err) {
        if (controllerRef.current !== controller) return;
        if (err instanceof DOMException && err.name === "AbortError") {
          setError("Response stopped.");
        } else {
          setError(err instanceof Error ? err.message : "Something went wrong. Please try again.");
        }
        // The question stays visible so it can be retried; nothing was saved on the server.
      } finally {
        if (controllerRef.current === controller) {
          loadingRef.current = false;
          setLoading(false);
        }
      }
    },
    [commit]
  );

  /** Returns true when the message was accepted (so the caller can clear its input). */
  const send = useCallback(
    (text: string): boolean => {
      const trimmed = text.trim();
      if (trimmed.length < MIN_MESSAGE_CHARS || loadingRef.current) return false;
      void run(trimmed, messagesRef.current, false);
      return true;
    },
    [run]
  );

  /** Re-asks the most recent question. A reply is replaced on the server; a failed question is sent again. */
  const regenerate = useCallback((): boolean => {
    if (loadingRef.current) return false;
    const current = messagesRef.current;
    let idx = -1;
    for (let i = current.length - 1; i >= 0; i--) {
      if (current[i].role === "user") {
        idx = i;
        break;
      }
    }
    if (idx < 0 || current[idx].fromReview) return false;
    const replacingReply = current[current.length - 1].role === "assistant";
    void run(current[idx].content, current.slice(0, idx), replacingReply && conversationIdRef.current !== null);
    return true;
  }, [run]);

  const stop = useCallback(() => {
    controllerRef.current?.abort();
  }, []);

  const reset = useCallback(() => {
    controllerRef.current?.abort();
    controllerRef.current = null;
    loadingRef.current = false;
    conversationIdRef.current = null;
    setLoading(false);
    setError(null);
    commit([]);
  }, [commit]);

  /** Opens one of the student's saved conversations. */
  const loadConversation = useCallback(
    async (conversationId: number): Promise<void> => {
      controllerRef.current?.abort();
      controllerRef.current = null;
      loadingRef.current = false;
      setLoading(false);
      setError(null);
      try {
        const data = await getConversation(conversationId);
        conversationIdRef.current = data.conversation_id;
        commit(
          data.messages.map((m) => ({
            role: m.role,
            content: m.content,
            sources: m.sources.length > 0 ? m.sources : undefined,
          }))
        );
      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not open that conversation.");
      }
    },
    [commit]
  );

  const addReview = useCallback(
    (userSummary: string, aiReview: string, sourceLabel: string) => {
      setError(null);
      commit([
        ...messagesRef.current,
        { role: "user", content: userSummary, fromReview: true },
        { role: "assistant", content: aiReview, sources: [sourceLabel], fromReview: true },
      ]);
    },
    [commit]
  );

  return { messages, loading, error, send, regenerate, stop, reset, addReview, loadConversation };
}
