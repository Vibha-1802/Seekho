// Opt-in: keep recordings on this device (IndexedDB) so she can hear her first try.
// Off by default. Nothing is sent to the server for this.

const KEY = 'didi-keep-recordings';

export function keepRecordings() {
  try {
    return localStorage.getItem(KEY) === '1';
  } catch {
    return false;
  }
}

export function setKeepRecordings(on) {
  try {
    localStorage.setItem(KEY, on ? '1' : '0');
  } catch {
    // Lasts only for this page then.
  }
}

function idb() {
  return new Promise((resolve, reject) => {
    const open = indexedDB.open('didi-recordings', 1);
    open.onupgradeneeded = () => open.result.createObjectStore('audio');
    open.onsuccess = () => resolve(open.result);
    open.onerror = () => reject(open.error);
  });
}

async function run(mode, action) {
  const db = await idb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction('audio', mode);
    const request = action(tx.objectStore('audio'));
    tx.oncomplete = () => resolve(request?.result);
    tx.onerror = () => reject(tx.error);
  });
}

export const browserStore = {
  put: (id, blob) => run('readwrite', (s) => s.put(blob, id)),
  get: (id) => run('readonly', (s) => s.get(id)),
  remove: (id) => run('readwrite', (s) => s.delete(id)),
  clear: () => run('readwrite', (s) => s.clear()),
};

/** Saves only when she has turned keeping on. Returns true if saved. */
export async function saveRecording(attemptId, blob, { enabled = keepRecordings(), store = browserStore } = {}) {
  if (!enabled || !attemptId || !blob) return false;
  await store.put(attemptId, blob);
  return true;
}

export const getRecording = (attemptId, store = browserStore) => store.get(attemptId).catch(() => null);
export const deleteRecording = (attemptId, store = browserStore) => store.remove(attemptId).catch(() => {});
export const deleteAllRecordings = (store = browserStore) => store.clear().catch(() => {});
