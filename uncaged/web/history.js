"use strict";

// Store one conversation per record. IndexedDB can store a Blob directly, including
// shared references between A and B. Revisions protect edits from other tabs.
class ChatHistory {
  constructor(onChange) {
    if ("BroadcastChannel" in window) {
      this.channel = new BroadcastChannel("uncaged.history");
      this.channel.onmessage = onChange;
    }
  }
  async open(legacy) {
    this.db = await new Promise((resolve, reject) => {
      const req = indexedDB.open("uncaged", 1);
      req.onupgradeneeded = () => req.result.createObjectStore("chats", {keyPath:"id"});
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
    });
    this.db.onversionchange = () => this.db.close();
    if (legacy.length) {
      await this.write(table => {
        for (const c of legacy) {
          const req = table.get(c.id);
          req.onsuccess = () => { if (!req.result) table.add({...c, revision:1}); };
        }
      });
      // Remove the old JSON only after the entire migration has committed.
      try { localStorage.removeItem("uncaged.chats"); } catch {}
    }
    return this.all();
  }
  all() {
    return new Promise((resolve, reject) => {
      const req = this.db.transaction("chats").objectStore("chats").getAll();
      req.onsuccess = () => resolve(req.result.sort((a,b) => b.created-a.created));
      req.onerror = () => reject(req.error);
    });
  }
  write(apply) {
    return new Promise((resolve, reject) => {
      const tx = this.db.transaction("chats", "readwrite");
      tx.oncomplete = resolve;
      tx.onabort = () => reject(tx.error || new Error("Another tab changed this conversation."));
      try { apply(tx.objectStore("chats"), tx); } catch (e) { tx.abort(); reject(e); }
    });
  }
  async change(c, remove=false) {
    if (c.temporary) return;
    const revision = c.revision || 0;
    await this.write((table,tx) => {
      const req = table.get(c.id);
      req.onsuccess = () => {
        if ((req.result?.revision || 0) !== revision) return tx.abort();
        if (remove) table.delete(c.id);
        else table.put({...c, revision:revision+1});
      };
    });
    if (!remove) c.revision = revision+1;
    this.channel?.postMessage(c.id);
  }
}
