const TOKEN_KEY = "chat_app_session_token";
const GROUP_ROOM_ID = "everyone";

function loadStoredToken() {
  return sessionStorage.getItem(TOKEN_KEY) || localStorage.getItem(TOKEN_KEY);
}

function saveStoredToken(token, remember) {
  sessionStorage.setItem(TOKEN_KEY, token);
  if (remember) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

function clearStoredToken() {
  sessionStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(TOKEN_KEY);
}

const state = {
  token: loadStoredToken(),
  me: null,
  users: [],
  activeChat: GROUP_ROOM_ID,
  messages: [],
  unread: {},
  lanUrls: [],
  eventSource: null,
  typingTimer: null,
  peerTypingTimer: null,
};

const loginView = document.getElementById("login-view");
const chatView = document.getElementById("chat-view");
const loginForm = document.getElementById("login-form");
const usernameInput = document.getElementById("username-input");
const passwordRow = document.getElementById("password-row");
const passwordInput = document.getElementById("password-input");
const rememberCheckbox = document.getElementById("remember-checkbox");
const loginError = document.getElementById("login-error");
const quickUsersEl = document.getElementById("quick-users");
const loginWifiBox = document.getElementById("login-wifi-box");
const loginWifiUrls = document.getElementById("login-wifi-urls");

const sidebar = document.getElementById("sidebar");
const sidebarBackdrop = document.getElementById("sidebar-backdrop");
const mobileMenuBtn = document.getElementById("mobile-menu-btn");
const groupListEl = document.getElementById("group-list");
const peerListEl = document.getElementById("peer-list");
const sidebarWifiBox = document.getElementById("sidebar-wifi-box");
const sidebarWifiUrl = document.getElementById("sidebar-wifi-url");
const copyWifiBtn = document.getElementById("copy-wifi-btn");

const meAvatarEl = document.getElementById("me-avatar");
const meDisplayNameEl = document.getElementById("me-display-name");
const meUsernameEl = document.getElementById("me-username");
const logoutBtn = document.getElementById("logout-btn");

const peerAvatarEl = document.getElementById("peer-avatar");
const peerDisplayNameEl = document.getElementById("peer-display-name");
const peerStatusEl = document.getElementById("peer-status");
const startVoiceBtn = document.getElementById("start-voice-btn");
const startVideoBtn = document.getElementById("start-video-btn");
const connectionPill = document.getElementById("connection-pill");
const toastContainer = document.getElementById("toast-container");
const voiceBar = document.getElementById("voice-bar");
const voiceStatus = document.getElementById("voice-status");
const voiceAcceptBtn = document.getElementById("voice-accept-btn");
const voiceMuteBtn = document.getElementById("voice-mute-btn");
const voiceEndBtn = document.getElementById("voice-end-btn");
const remoteAudio = document.getElementById("remote-audio");
const videoGrid = document.getElementById("video-grid");
const localVideo = document.getElementById("local-video");
const remoteVideo = document.getElementById("remote-video");
const callModal = document.getElementById("call-modal");
const callModalTitle = document.getElementById("call-modal-title");
const callModalBody = document.getElementById("call-modal-body");
const callModalAnswer = document.getElementById("call-modal-answer");
const callModalDecline = document.getElementById("call-modal-decline");
const adminToggleBtn = document.getElementById("admin-toggle-btn");
const pinnedBanner = document.getElementById("pinned-banner");
const adminPanel = document.getElementById("admin-panel");
const adminDeleteAllBtn = document.getElementById("admin-delete-all-btn");
const adminMuteUser = document.getElementById("admin-mute-user");
const adminMuteBtn = document.getElementById("admin-mute-btn");
const adminPinInput = document.getElementById("admin-pin-input");
const adminPinBtn = document.getElementById("admin-pin-btn");
const adminSpecialInput = document.getElementById("admin-special-input");
const adminSpecialBtn = document.getElementById("admin-special-btn");

const messagesContainer = document.getElementById("messages-container");
const messagesList = document.getElementById("messages-list");
const emptyState = document.getElementById("empty-state");
const typingIndicator = document.getElementById("typing-indicator");
const messageForm = document.getElementById("message-form");
const messageInput = document.getElementById("message-input");

async function apiFetch(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (state.token) {
    headers.Authorization = `Bearer ${state.token}`;
  }
  if (options.body && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  const res = await fetch(path, { ...options, headers });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(data.error || `Request failed (${res.status})`);
    err.status = res.status;
    throw err;
  }
  return data;
}

function initials(name) {
  const parts = name.trim().split(/\s+/);
  if (parts.length >= 2) {
    return (parts[0][0] + parts[1][0]).toUpperCase();
  }
  return name.slice(0, 2).toUpperCase();
}

function formatTime(iso) {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function getUserByUsername(username) {
  return state.users.find((u) => u.username === username) || null;
}

function showLoginError(message) {
  if (!message) {
    loginError.textContent = "";
    loginError.classList.add("hidden");
    return;
  }
  loginError.textContent = message;
  loginError.classList.remove("hidden");
}

function closeMobileSidebar() {
  sidebar.classList.remove("open");
  sidebarBackdrop.classList.add("hidden");
}

function openMobileSidebar() {
  sidebar.classList.add("open");
  sidebarBackdrop.classList.remove("hidden");
}

function renderWifiInfo(urls) {
  state.lanUrls = urls || [];
  if (state.lanUrls.length > 0) {
    loginWifiBox.classList.remove("hidden");
    loginWifiUrls.innerHTML = "";
    for (const url of state.lanUrls) {
      const pill = document.createElement("span");
      pill.className = "wifi-url-pill";
      pill.textContent = url;
      loginWifiUrls.appendChild(pill);
    }

    sidebarWifiBox.classList.remove("hidden");
    sidebarWifiUrl.textContent = state.lanUrls[0];
  }
}

function renderQuickUsers(users) {
  quickUsersEl.innerHTML = "";
  for (const u of users) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "quick-user-btn";
    btn.innerHTML = `
      <span class="quick-user-left">
        <span class="avatar" style="background: ${u.avatar_color}">${initials(u.display_name)}</span>
        <span class="quick-user-meta">
          <div class="user-name">${u.display_name}</div>
          <div class="user-handle">${u.username}</div>
        </span>
      </span>
      <span class="quick-user-action">&rarr;</span>
    `;
    btn.addEventListener("click", () => signIn(u.username));
    quickUsersEl.appendChild(btn);
  }
}

function makeConversationItem({ id, title, subtitle, color, badgeText, online, isGroup }) {
  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = `peer-item ${state.activeChat === id ? "active" : ""}`;

  const unreadCount = state.unread[id] || 0;
  const dotHtml = isGroup
    ? ""
    : `<span class="status-dot ${online ? "online" : ""}"></span>`;
  const unreadHtml =
    unreadCount > 0 ? `<span class="unread-badge">${unreadCount}</span>` : "";

  btn.innerHTML = `
    <div class="avatar" style="background: ${color}">
      ${badgeText}
      ${dotHtml}
    </div>
    <div class="user-meta">
      <div class="user-name">${title}</div>
      <div class="user-handle">${subtitle}</div>
    </div>
    ${unreadHtml}
  `;
  btn.addEventListener("click", () => selectConversation(id));
  return btn;
}

function renderSidebarAndHeader() {
  if (!state.me) return;

  meAvatarEl.style.background = state.me.avatar_color;
  meAvatarEl.textContent = initials(state.me.display_name);
  meDisplayNameEl.textContent = state.me.display_name;
  meUsernameEl.textContent = state.me.username;

  const onlineCount = state.users.filter((u) => u.online).length;

  groupListEl.innerHTML = "";
  groupListEl.appendChild(
    makeConversationItem({
      id: GROUP_ROOM_ID,
      title: "Everyone (Group Chat)",
      subtitle: `${onlineCount} of ${state.users.length} online`,
      color: "#4f46e5",
      badgeText: "#",
      isGroup: true,
    })
  );

  peerListEl.innerHTML = "";
  const peers = state.users.filter((u) => u.username !== state.me.username);
  for (const peer of peers) {
    peerListEl.appendChild(
      makeConversationItem({
        id: peer.username,
        title: peer.display_name,
        subtitle: peer.online ? "Online" : peer.username,
        color: peer.avatar_color,
        badgeText: initials(peer.display_name),
        online: peer.online,
        isGroup: false,
      })
    );
  }

  if (state.activeChat === GROUP_ROOM_ID) {
    peerAvatarEl.style.background = "#4f46e5";
    peerAvatarEl.textContent = "#";
    peerDisplayNameEl.textContent = "Everyone (Group Chat)";
    peerStatusEl.textContent = `${onlineCount} of ${state.users.length} members online`;
  } else {
    const activePeer = getUserByUsername(state.activeChat);
    if (activePeer) {
      peerAvatarEl.style.background = activePeer.avatar_color;
      peerAvatarEl.innerHTML = `
        ${initials(activePeer.display_name)}
        <span class="status-dot ${activePeer.online ? "online" : ""}"></span>
      `;
      peerDisplayNameEl.textContent = activePeer.display_name;
      peerStatusEl.textContent = `${activePeer.username} · ${activePeer.online ? "Online" : "Offline"}`;
    }
  }
}

function appendMessageElement(msg) {
  const isMe = msg.sender === state.me.username;
  const senderUser = getUserByUsername(msg.sender);
  const senderLabel = isMe ? "You" : (senderUser ? senderUser.display_name : msg.sender);

  const row = document.createElement("div");
  row.className = `message-row ${isMe ? "me" : "peer"}`;
  row.dataset.id = String(msg.id);

  const meta = document.createElement("div");
  meta.className = "message-meta";
  meta.textContent = `${senderLabel} · ${formatTime(msg.created_at)}`;

  const bubble = document.createElement("div");
  bubble.className = "message-bubble";
  bubble.textContent = msg.body;

  row.appendChild(meta);
  row.appendChild(bubble);
  messagesList.appendChild(row);
}

function renderMessages() {
  messagesList.innerHTML = "";
  if (state.messages.length === 0) {
    emptyState.classList.remove("hidden");
  } else {
    emptyState.classList.add("hidden");
    for (const msg of state.messages) {
      appendMessageElement(msg);
    }
  }
  messagesContainer.scrollTop = messagesContainer.scrollHeight;
}

function conversationKeyForMessage(msg) {
  if (msg.recipient === GROUP_ROOM_ID) {
    return GROUP_ROOM_ID;
  }
  return msg.sender === state.me.username ? msg.recipient : msg.sender;
}

function handleIncomingMessage(msg) {
  const convId = conversationKeyForMessage(msg);
  if (convId !== state.activeChat) {
    state.unread[convId] = (state.unread[convId] || 0) + 1;
    renderSidebarAndHeader();
    return;
  }
  if (state.messages.some((m) => m.id === msg.id)) return;
  state.messages.push(msg);
  emptyState.classList.add("hidden");
  appendMessageElement(msg);
  messagesContainer.scrollTop = messagesContainer.scrollHeight;
}

async function selectConversation(chatId) {
  state.activeChat = chatId;
  state.unread[chatId] = 0;
  typingIndicator.classList.add("hidden");
  closeMobileSidebar();
  renderSidebarAndHeader();

  const msgRes = await apiFetch(`/api/messages?with=${encodeURIComponent(chatId)}`);
  state.messages = msgRes.messages;
  renderMessages();
  messageInput.focus();
}

function connectEvents() {
  if (state.eventSource) {
    state.eventSource.close();
  }
  const url = `/api/events?token=${encodeURIComponent(state.token)}`;
  const es = new EventSource(url);
  state.eventSource = es;

  es.onopen = () => {
    connectionPill.textContent = "Live";
    connectionPill.classList.add("live");
  };

  es.onerror = () => {
    connectionPill.textContent = "Reconnecting...";
    connectionPill.classList.remove("live");
  };

  es.onmessage = (event) => {
    try {
      const payload = JSON.parse(event.data);
      if (payload.type === "presence") {
        state.users = payload.users;
        renderSidebarAndHeader();
      } else if (payload.type === "message") {
        handleIncomingMessage(payload.message);
        if (payload.message.sender !== state.me.username) {
          typingIndicator.classList.add("hidden");
          const senderUser = getUserByUsername(payload.message.sender);
          const senderName = senderUser ? senderUser.display_name : payload.message.sender;
          const body = payload.message.body || "";
          if (body.startsWith("🎙️")) {
            notifyVoice("Voice Call (Optional)", `${senderName} started a voice call`);
          } else {
            const preview = body.length > 80 ? `${body.slice(0, 77)}...` : body;
            notifyVoice(`New message from ${senderName}`, preview);
          }
        }
      } else if (payload.type === "signal") {
        handleSignal(payload.sender, payload.signal);
      } else if (payload.type === "messages_cleared") {
        state.messages = [];
        messagesList.innerHTML = "";
        emptyState.classList.remove("hidden");
        pinnedBanner.classList.add("hidden");
        showToast("Messages Cleared", "Admin deleted all messages.");
      } else if (payload.type === "admin_state") {
        renderPinnedBanner(payload.pinned_message);
        state.mutedUsers = payload.muted_users || [];
      } else if (payload.type === "typing") {
        const matchesActive =
          (payload.recipient === GROUP_ROOM_ID && state.activeChat === GROUP_ROOM_ID) ||
          (payload.recipient === state.me.username && state.activeChat === payload.sender);
        if (matchesActive && payload.sender !== state.me.username) {
          const senderUser = getUserByUsername(payload.sender);
          const name = senderUser ? senderUser.display_name : payload.sender;
          if (payload.typing) {
            typingIndicator.textContent = `${name} is typing...`;
            typingIndicator.classList.remove("hidden");
            clearTimeout(state.peerTypingTimer);
            state.peerTypingTimer = setTimeout(() => {
              typingIndicator.classList.add("hidden");
            }, 3000);
          } else {
            typingIndicator.classList.add("hidden");
          }
        }
      }
    } catch {
      // Ignore malformed events
    }
  };
}

async function enterChat() {
  loginView.classList.add("hidden");
  chatView.classList.remove("hidden");

  const usersRes = await apiFetch("/api/users");
  state.users = usersRes.users;
  state.activeChat = GROUP_ROOM_ID;
  state.unread = {};

  if (state.me && state.me.is_admin) {
    adminToggleBtn.classList.remove("hidden");
    adminMuteUser.innerHTML = "";
    state.users
      .filter((u) => u.username !== state.me.username)
      .forEach((u) => {
        const opt = document.createElement("option");
        opt.value = u.username;
        opt.textContent = u.display_name;
        adminMuteUser.appendChild(opt);
      });
  } else {
    adminToggleBtn.classList.add("hidden");
    adminPanel.classList.add("hidden");
  }

  renderSidebarAndHeader();

  const msgRes = await apiFetch(`/api/messages?with=${encodeURIComponent(state.activeChat)}`);
  state.messages = msgRes.messages;
  renderMessages();

  connectEvents();
  setupWebPush();
  messageInput.focus();
}

function urlBase64ToUint8Array(base64String) {
  const padding = "=".repeat((4 - (base64String.length % 4)) % 4);
  const base64 = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
  const rawData = atob(base64);
  const outputArray = new Uint8Array(rawData.length);
  for (let i = 0; i < rawData.length; ++i) {
    outputArray[i] = rawData.charCodeAt(i);
  }
  return outputArray;
}

async function setupWebPush() {
  if (!("serviceWorker" in navigator) || !("PushManager" in window)) return;
  try {
    const reg = await navigator.serviceWorker.register("/sw.js");
    if (Notification.permission === "default") {
      await Notification.requestPermission();
    }
    if (Notification.permission !== "granted") return;
    const keyRes = await apiFetch("/api/push/vapid_public_key");
    if (!keyRes.publicKey) return;
    let sub = await reg.pushManager.getSubscription();
    if (!sub) {
      sub = await reg.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: urlBase64ToUint8Array(keyRes.publicKey),
      });
    }
    await apiFetch("/api/push/subscribe", {
      method: "POST",
      body: JSON.stringify(sub.toJSON()),
    });
  } catch {
    // Ignore if push is unsupported or blocked
  }
}

function renderPinnedBanner(pinned) {
  if (pinned && pinned.text) {
    pinnedBanner.textContent = `📌 Pinned by ${pinned.by}: ${pinned.text}`;
    pinnedBanner.classList.remove("hidden");
  } else {
    pinnedBanner.classList.add("hidden");
  }
}

usernameInput.addEventListener("input", () => {
  if (usernameInput.value.trim().toLowerCase() === "shayaan.shan66472.gameing") {
    passwordRow.classList.remove("hidden");
  } else {
    passwordRow.classList.add("hidden");
  }
});

async function signIn(username) {
  showLoginError("");
  try {
    const res = await apiFetch("/api/login", {
      method: "POST",
      body: JSON.stringify({
        username: username.trim(),
        password: passwordInput ? passwordInput.value : "",
      }),
    });
    state.token = res.token;
    state.me = res.user;
    state.mutedUsers = res.muted_users || [];
    renderPinnedBanner(res.pinned_message);
    saveStoredToken(res.token, rememberCheckbox.checked);
    await enterChat();
  } catch (err) {
    if (err.message && err.message.toLowerCase().includes("password")) {
      usernameInput.value = username.trim();
      passwordRow.classList.remove("hidden");
      passwordInput.focus();
    }
    showLoginError(err.message);
  }
}

async function signOut() {
  if (state.eventSource) {
    state.eventSource.close();
    state.eventSource = null;
  }
  try {
    if (state.token) {
      await apiFetch("/api/logout", { method: "POST" });
    }
  } catch {
    // Ignore logout errors
  }
  clearStoredToken();
  state.token = null;
  state.me = null;
  state.messages = [];
  state.unread = {};
  closeMobileSidebar();
  chatView.classList.add("hidden");
  loginView.classList.remove("hidden");
  usernameInput.value = "";
  showLoginError("");
}

function sendTyping(isTyping) {
  if (!state.activeChat || !state.token) return;
  apiFetch("/api/typing", {
    method: "POST",
    body: JSON.stringify({ recipient: state.activeChat, typing: isTyping }),
  }).catch(() => {});
}

loginForm.addEventListener("submit", (e) => {
  e.preventDefault();
  signIn(usernameInput.value);
});

logoutBtn.addEventListener("click", signOut);
mobileMenuBtn.addEventListener("click", openMobileSidebar);
sidebarBackdrop.addEventListener("click", closeMobileSidebar);

copyWifiBtn.addEventListener("click", async () => {
  const url = state.lanUrls[0];
  if (!url) return;
  try {
    await navigator.clipboard.writeText(url);
    copyWifiBtn.textContent = "Copied!";
    setTimeout(() => {
      copyWifiBtn.textContent = "Copy";
    }, 1500);
  } catch {
    copyWifiBtn.textContent = url;
  }
});

function showToast(title, body) {
  if (!toastContainer) return;
  const toast = document.createElement("div");
  toast.className = "toast";
  const titleEl = document.createElement("div");
  titleEl.className = "toast-title";
  titleEl.textContent = title;
  const bodyEl = document.createElement("div");
  bodyEl.className = "toast-body";
  bodyEl.textContent = body;
  toast.appendChild(titleEl);
  toast.appendChild(bodyEl);
  toastContainer.appendChild(toast);
  setTimeout(() => {
    toast.remove();
  }, 4000);
}

function sendBrowserNotification(title, body) {
  if (!("Notification" in window)) return;
  if (Notification.permission === "granted") {
    new Notification(title, { body });
  }
}

function notifyVoice(title, body) {
  showToast(title, body);
  sendBrowserNotification(title, body);
}

const voiceState = {
  pc: null,
  localStream: null,
  peer: null,
  pendingOffer: null,
  muted: false,
  isVideo: false,
  ringTimer: null,
};

function playRingToneOnce() {
  try {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) return;
    const ctx = new AudioCtx();
    const now = ctx.currentTime;
    [523.25, 659.25].forEach((freq, idx) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.value = freq;
      gain.gain.setValueAtTime(0.12, now + idx * 0.18);
      gain.gain.exponentialRampToValueAtTime(0.001, now + idx * 0.18 + 0.16);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(now + idx * 0.18);
      osc.stop(now + idx * 0.18 + 0.17);
    });
    setTimeout(() => ctx.close().catch(() => {}), 600);
  } catch {
    // Ignore audio context restrictions
  }
}

function startRingtone() {
  stopRingtone();
  playRingToneOnce();
  voiceState.ringTimer = setInterval(playRingToneOnce, 2000);
}

function stopRingtone() {
  if (voiceState.ringTimer) {
    clearInterval(voiceState.ringTimer);
    voiceState.ringTimer = null;
  }
}

async function sendSignal(recipient, signal) {
  await apiFetch("/api/signal", {
    method: "POST",
    body: JSON.stringify({ recipient, signal }),
  });
}

function cleanupVoiceCall() {
  stopRingtone();
  if (voiceState.localStream) {
    voiceState.localStream.getTracks().forEach((t) => t.stop());
    voiceState.localStream = null;
  }
  if (voiceState.pc) {
    voiceState.pc.close();
    voiceState.pc = null;
  }
  voiceState.peer = null;
  voiceState.pendingOffer = null;
  voiceState.muted = false;
  voiceState.isVideo = false;
  voiceMuteBtn.textContent = "Mute";
  voiceAcceptBtn.classList.add("hidden");
  voiceMuteBtn.classList.add("hidden");
  voiceBar.classList.add("hidden");
  videoGrid.classList.add("hidden");
  callModal.classList.add("hidden");
  remoteAudio.srcObject = null;
  localVideo.srcObject = null;
  remoteVideo.srcObject = null;
}

function createPeerConnection(peerUsername) {
  const pc = new RTCPeerConnection({
    iceServers: [{ urls: "stun:stun.l.google.com:19302" }],
  });
  pc.onicecandidate = (e) => {
    if (e.candidate) {
      sendSignal(peerUsername, { kind: "ice", candidate: e.candidate }).catch(() => {});
    }
  };
  pc.ontrack = (e) => {
    if (e.streams && e.streams[0]) {
      remoteAudio.srcObject = e.streams[0];
      if (voiceState.isVideo) {
        remoteVideo.srcObject = e.streams[0];
      }
    }
  };
  pc.onconnectionstatechange = () => {
    if (pc.connectionState === "connected") {
      const u = getUserByUsername(peerUsername);
      voiceStatus.textContent = `🎙️ In voice call with ${u ? u.display_name : peerUsername}`;
    } else if (pc.connectionState === "disconnected" || pc.connectionState === "failed" || pc.connectionState === "closed") {
      cleanupVoiceCall();
    }
  };
  return pc;
}

async function handleSignal(sender, signal) {
  if (!signal || !signal.kind) return;
  const senderUser = getUserByUsername(sender);
  const senderName = senderUser ? senderUser.display_name : sender;

  if (signal.kind === "offer") {
    voiceState.peer = sender;
    voiceState.pendingOffer = signal.sdp;
    voiceState.isVideo = Boolean(signal.video);
    const label = voiceState.isVideo ? "video" : "voice";
    voiceStatus.textContent = `📞 Incoming ${label} call from ${senderName} (optional)`;
    voiceAcceptBtn.classList.remove("hidden");
    voiceMuteBtn.classList.add("hidden");
    voiceEndBtn.textContent = "Decline";
    voiceBar.classList.remove("hidden");
    callModalTitle.textContent = `Incoming ${voiceState.isVideo ? "Video" : "Voice"} Call`;
    callModalBody.textContent = `${senderName} is calling you`;
    callModal.classList.remove("hidden");
    startRingtone();
    notifyVoice(`Incoming ${voiceState.isVideo ? "Video" : "Voice"} Call`, `${senderName} is calling (optional)`);
  } else if (signal.kind === "answer" && voiceState.pc) {
    await voiceState.pc.setRemoteDescription(new RTCSessionDescription(signal.sdp));
    voiceStatus.textContent = `🎙️ In voice call with ${senderName}`;
    voiceMuteBtn.classList.remove("hidden");
    voiceEndBtn.textContent = "End";
  } else if (signal.kind === "ice" && voiceState.pc && signal.candidate) {
    try {
      await voiceState.pc.addIceCandidate(new RTCIceCandidate(signal.candidate));
    } catch {
      // Ignore ICE candidate errors
    }
  } else if (signal.kind === "hangup") {
    cleanupVoiceCall();
    showToast("Voice Call Ended", `${senderName} ended the call.`);
  }
}

voiceAcceptBtn.addEventListener("click", async () => {
  if (!voiceState.peer || !voiceState.pendingOffer) return;
  stopRingtone();
  const peer = voiceState.peer;
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    alert("Microphone requires HTTPS (or localhost). Open this app over HTTPS to use voice on a phone.");
    cleanupVoiceCall();
    return;
  }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: true,
      video: voiceState.isVideo,
    });
    voiceState.localStream = stream;
    if (voiceState.isVideo) {
      localVideo.srcObject = stream;
      videoGrid.classList.remove("hidden");
    }
    const pc = createPeerConnection(peer);
    voiceState.pc = pc;
    stream.getTracks().forEach((track) => pc.addTrack(track, stream));
    await pc.setRemoteDescription(new RTCSessionDescription(voiceState.pendingOffer));
    const answer = await pc.createAnswer();
    await pc.setLocalDescription(answer);
    await sendSignal(peer, { kind: "answer", sdp: answer });
    voiceAcceptBtn.classList.add("hidden");
    voiceMuteBtn.classList.remove("hidden");
    voiceEndBtn.textContent = "End";
    const u = getUserByUsername(peer);
    voiceStatus.textContent = `🎙️ In voice call with ${u ? u.display_name : peer}`;
  } catch (err) {
    alert(`Microphone access failed: ${err.message}`);
    cleanupVoiceCall();
  }
});

function toggleMute() {
  voiceState.muted = !voiceState.muted;
  if (voiceState.localStream) {
    voiceState.localStream.getAudioTracks().forEach((t) => {
      t.enabled = !voiceState.muted;
    });
  }
  const label = voiceState.muted ? "Unmute" : "Mute";
  voiceMuteBtn.textContent = label;
}

voiceMuteBtn.addEventListener("click", toggleMute);
callModalAnswer.addEventListener("click", () => {
  callModal.classList.add("hidden");
  voiceAcceptBtn.click();
});
callModalDecline.addEventListener("click", () => {
  callModal.classList.add("hidden");
  voiceEndBtn.click();
});

voiceEndBtn.addEventListener("click", () => {
  if (voiceState.peer) {
    sendSignal(voiceState.peer, { kind: "hangup" }).catch(() => {});
  }
  cleanupVoiceCall();
});

adminToggleBtn.addEventListener("click", () => {
  adminPanel.classList.toggle("hidden");
});

adminDeleteAllBtn.addEventListener("click", async () => {
  if (!confirm("Delete ALL messages in the database?")) return;
  try {
    await apiFetch("/api/admin/delete_all", { method: "POST" });
  } catch (err) {
    alert(err.message);
  }
});

adminMuteBtn.addEventListener("click", async () => {
  const target = adminMuteUser.value;
  if (!target) return;
  const isMuted = (state.mutedUsers || []).includes(target);
  try {
    const res = await apiFetch("/api/admin/mute", {
      method: "POST",
      body: JSON.stringify({ username: target, muted: !isMuted }),
    });
    state.mutedUsers = res.muted_users || [];
    showToast("Mute Updated", `${target} is now ${!isMuted ? "muted" : "unmuted"}.`);
  } catch (err) {
    alert(err.message);
  }
});

adminPinBtn.addEventListener("click", async () => {
  try {
    await apiFetch("/api/admin/pin", {
      method: "POST",
      body: JSON.stringify({ text: adminPinInput.value.trim() }),
    });
    adminPinInput.value = "";
  } catch (err) {
    alert(err.message);
  }
});

adminSpecialBtn.addEventListener("click", async () => {
  const body = adminSpecialInput.value.trim();
  if (!body) return;
  try {
    const res = await apiFetch("/api/admin/special", {
      method: "POST",
      body: JSON.stringify({ body }),
    });
    adminSpecialInput.value = "";
    handleIncomingMessage(res.message);
  } catch (err) {
    alert(err.message);
  }
});

async function startCall(withVideo) {
  if (!state.activeChat || !state.me) return;
  if ("Notification" in window && Notification.permission === "default") {
    try {
      await Notification.requestPermission();
    } catch {
      // Ignore permission prompt errors
    }
  }

  startVoiceBtn.disabled = true;
  startVideoBtn.disabled = true;
  try {
    const label = withVideo ? "video" : "voice";
    const body = `${withVideo ? "📹" : "🎙️"} ${state.me.display_name} started a ${label} call (optional)`;
    const res = await apiFetch("/api/messages", {
      method: "POST",
      body: JSON.stringify({ recipient: state.activeChat, body }),
    });
    handleIncomingMessage(res.message);
    notifyVoice(`${withVideo ? "Video" : "Voice"} Call Started`, `Optional ${label} call notification sent.`);

    if (state.activeChat !== GROUP_ROOM_ID) {
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        showToast("HTTPS Required for Mic", "Phones block microphone on plain HTTP. Use localhost or HTTPS.");
        return;
      }
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true, video: withVideo });
        voiceState.localStream = stream;
        voiceState.peer = state.activeChat;
        voiceState.isVideo = withVideo;
        if (withVideo) {
          localVideo.srcObject = stream;
          videoGrid.classList.remove("hidden");
        }
        const pc = createPeerConnection(state.activeChat);
        voiceState.pc = pc;
        stream.getTracks().forEach((track) => pc.addTrack(track, stream));
        const offer = await pc.createOffer();
        await pc.setLocalDescription(offer);
        await sendSignal(state.activeChat, { kind: "offer", sdp: offer, video: withVideo });
        const peerUser = getUserByUsername(state.activeChat);
        voiceStatus.textContent = `📞 Calling ${peerUser ? peerUser.display_name : state.activeChat}...`;
        voiceAcceptBtn.classList.add("hidden");
        voiceMuteBtn.classList.remove("hidden");
        voiceEndBtn.textContent = "End";
        voiceBar.classList.remove("hidden");
      } catch (micErr) {
        showToast("Media Unavailable", micErr.message);
      }
    }
  } catch (err) {
    alert(err.message);
  } finally {
    startVoiceBtn.disabled = false;
    startVideoBtn.disabled = false;
  }
}

startVoiceBtn.addEventListener("click", () => startCall(false));
startVideoBtn.addEventListener("click", () => startCall(true));

messageForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const body = messageInput.value.trim();
  if (!body || !state.activeChat) return;
  messageInput.value = "";
  messageInput.style.height = "auto";
  sendTyping(false);

  try {
    const res = await apiFetch("/api/messages", {
      method: "POST",
      body: JSON.stringify({ recipient: state.activeChat, body }),
    });
    handleIncomingMessage(res.message);
  } catch (err) {
    alert(err.message);
  }
});

messageInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    messageForm.requestSubmit();
  }
});

messageInput.addEventListener("input", () => {
  messageInput.style.height = "auto";
  messageInput.style.height = `${Math.min(messageInput.scrollHeight, 140)}px`;

  sendTyping(true);
  clearTimeout(state.typingTimer);
  state.typingTimer = setTimeout(() => sendTyping(false), 1800);
});

async function init() {
  try {
    const [usersRes, netRes] = await Promise.all([
      apiFetch("/api/users"),
      apiFetch("/api/network").catch(() => ({ lan_urls: [] })),
    ]);
    renderQuickUsers(usersRes.users);
    renderWifiInfo(netRes.lan_urls || []);
  } catch {
    // Fallback if endpoints are temporarily unavailable
  }

  if (state.token) {
    try {
      const meRes = await apiFetch("/api/me");
      state.me = meRes.user;
      await enterChat();
      return;
    } catch {
      clearStoredToken();
      state.token = null;
    }
  }
}

init();
