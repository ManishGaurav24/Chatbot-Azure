import { Calendar, Trash2 } from 'lucide-react';

const SidebarSkeleton = () => (
  <div className="space-y-3">
    {[...Array(10)].map((_, i) => (
      <div
        key={i}
        className="h-14 bg-gray-200 rounded-lg animate-pulse"
      />
    ))}
  </div>
);

const SidebarNew = ({
  sessions = [],
  loading,
  selectedSessionId,
  onSessionSelect,
  onNewChat,
  onDeleteSession,
}) => {
  const formatTimestamp = (ts) => {
    if (!ts) return '';
    return new Date(ts).toLocaleDateString();
  };

  const getPreviewText = (lastMessage) => {
    if (!lastMessage?.content) return 'New conversation';
    return lastMessage.content.slice(0, 35);
  };

  return (
    <div className="h-full w-80 bg-gray-50 flex flex-col border-r">
      {/* New Chat */}
      <div className="p-3">
        <button
          onClick={onNewChat}
          className="w-full bg-brand text-white py-3 rounded-lg font-medium"
        >
          New Chat
        </button>
      </div>

      {/* History */}
      <div className="flex-1 overflow-y-auto p-3">
        <h3 className="text-sm text-gray-500 mb-3 flex items-center gap-2">
          <Calendar size={14} />
          All Conversations
        </h3>

        {loading ? (
          <SidebarSkeleton />
        ) : (
          <div className="space-y-2">
            {sessions.map((session) => (
              <div
                key={session.session_id}
                className={`p-2 rounded-lg cursor-pointer flex justify-between items-center
                  ${selectedSessionId === session.session_id
                    ? 'bg-slate-300 shadow '
                    : 'hover:bg-slate-200'
                  }`}
              >
                <div
                  className="flex-1 min-w-0"
                  onClick={() => onSessionSelect(session.session_id)}
                >
                  <p className="text-sm font-medium truncate">
                    {getPreviewText(session.last_message)}
                  </p>

                  <p className="text-xs text-gray-400">
                    {formatTimestamp(session.last_message?.timestamp)}
                  </p>
                </div>

                {onDeleteSession && (
                  <Trash2
                    size={16}
                    className="text-red-400 hover:text-red-600 flex-shrink-0"
                    onClick={() => onDeleteSession(session.session_id)}
                  />
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};

export default SidebarNew;
