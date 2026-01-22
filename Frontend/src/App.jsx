import { useState, useEffect, useRef } from 'react';
import Navbar from './components/Navbar';
import ChatWindow from './components/ChatWindow';
import ChatInput from './components/ChatInput';
import SidebarNew from './components/SidebarNew';
import { Toaster, toast } from 'react-hot-toast';
import { createSession, getSessions, sendMessage, getSessionMessages, deleteSession } from './api/chatApi';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';

const App = () => {
  const [userData] = useState({
    userId: 'user-123',
    userRoles: [],
    userDetails: 'John Doe',
    userEmail: 'user@example.com',
  });

  const [sessionId, setSessionId] = useState('');
  const [messages, setMessages] = useState([]);
  const [inputMessage, setInputMessage] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const messagesEndRef = useRef(null);
  const queryClient = useQueryClient();

  /* -------------------- Sessions (React Query) -------------------- */

  const {
    data: sessionHistory = [],
    isLoading: sessionsLoading,
  } = useQuery({
    queryKey: ['sessions', userData.userId],
    queryFn: () => getSessions(userData.userId),
    staleTime: 1000 * 60 * 5, // 5 min
  });

  /* -------------------- Mutations -------------------- */

  const deleteSessionMutation = useMutation({
    mutationFn: ({ userId, sessionId }) =>
      deleteSession(userId, sessionId),

    onSuccess: (_, { sessionId: deletedId }) => {
      toast.success('Session deleted');
      queryClient.invalidateQueries(['sessions', userData.userId]);

      if (deletedId === sessionId) {
        setMessages([]);
        startNewChat();
      }
    },

    onError: () => {
      toast.error('Failed to delete session');
    },
  });

  /* -------------------- UI Helpers -------------------- */

  const updateFeedback = (messageId, feedback) => {
    setMessages((prev) =>
      prev.map((msg) =>
        msg.id === messageId ? { ...msg, feedback } : msg
      )
    );
  };



  const startNewChat = async () => {
    try {
      const newSessionId = await createSession();
      setSessionId(newSessionId);
      setMessages([]);
      queryClient.invalidateQueries(['sessions', userData.userId]);
    } catch (err) {
      console.error(err);
      toast.error('Failed to create new session');
    }
  };

  const handleSend = async () => {
    if (!inputMessage.trim()) return;

    const userMsg = { role: 'user', content: inputMessage.trim() };
    setMessages((prev) => [...prev, userMsg]);
    setInputMessage('');
    setIsLoading(true);

    try {
      const data = await sendMessage({
        message: userMsg.content,
        session_id: sessionId,
        user_id: userData.userId,
        user_roles: userData.userRoles,
        user_email: userData.userEmail,
      });
      // 🔍 DEBUG HERE
      console.log('Chat API response:', data);

      if (!data.message_id) {
        throw new Error('No message_id returned');
      }

      setMessages((prev) => [
        ...prev,
        {
          id: data.message_id,
          role: 'assistant',
          content: data.response,
          sources: data.sources || [],
          feedback: data.feedback || null,
        },
      ]);
    } catch (err) {
      console.error(err);
      toast.error('Error sending message');
    } finally {
      setIsLoading(false);
    }
  };

  const handleSessionSelect = async (selectedSessionId) => {
    setSessionId(selectedSessionId);
    setMessages([]);
    setIsLoading(true);

    try {
      const hist = await getSessionMessages(
        userData.userId,
        selectedSessionId
      );

      const normalized = (hist || []).map((msg) => ({
        ...msg,
        feedback: msg.thumbs_up
          ? 'positive'
          : msg.thumbs_down
            ? 'negative'
            : null,
      }));

      setMessages(normalized);
    } catch (err) {
      console.error(err);
      toast.error('Failed to load conversation history');
    } finally {
      setIsLoading(false);
    }
  };

  const handleDeleteSession = (sessionIdToDelete) => {
    if (!window.confirm('Delete this chat session?')) return;

    deleteSessionMutation.mutate({
      userId: userData.userId,
      sessionId: sessionIdToDelete,
    });
  };


  /* -------------------- Lifecycle -------------------- */

  useEffect(() => {
    startNewChat();
  }, []);

  /* -------------------- Render -------------------- */

  return (
    <div className="h-screen flex flex-col">
      <Toaster position="top-right" />

      <Navbar username={userData.userDetails} />

      <div className="flex flex-1 overflow-hidden">
        <div className="w-80 border-r">
          <SidebarNew
            sessions={sessionHistory}
            loading={sessionsLoading}
            onSessionSelect={handleSessionSelect}
            onNewChat={startNewChat}
            selectedSessionId={sessionId}
            onDeleteSession={handleDeleteSession}
          />
        </div>

        <div className="flex flex-col flex-1">
          <div className="flex-1 overflow-y-auto p-4">
            <ChatWindow
              messages={messages}
              isLoading={isLoading}
              sessionId={sessionId}
              messagesEndRef={messagesEndRef}
              updateFeedback={updateFeedback}
              userId={userData.userId}
            />
          </div>

          <div className="p-4 bg-white">
            <ChatInput
              inputMessage={inputMessage}
              setInputMessage={setInputMessage}
              handleSend={handleSend}
              handleKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault();
                  handleSend();
                }
              }}
              isLoading={isLoading}
            />
          </div>
        </div>
      </div>
    </div>
  );
};

export default App;
