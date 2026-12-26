/**
 * Часть скрипта документа фрейма, которая поднимает менеджер ipywidgets и
 * гоняет сообщения моделей между ним и ядром.
 *
 * Строка вставляется в `FRAME_DOCUMENT` как есть и живёт в общем замыкании
 * его скрипта: `host`, `tell`, `measure`, `fail` и состояние менеджера
 * объявлены там. Адреса библиотек подставляет `FRAME_DOCUMENT`.
 */
export const WIDGETS_SCRIPT = `  // --- Виджеты --------------------------------------------------------------
  function toBytes(text) {
    var raw = atob(text);
    var bytes = new Uint8Array(raw.length);
    for (var i = 0; i < raw.length; i += 1) bytes[i] = raw.charCodeAt(i);
    return bytes.buffer;
  }

  function toText(buffer) {
    var bytes = new Uint8Array(buffer.buffer || buffer);
    var raw = "";
    for (var i = 0; i < bytes.length; i += 1) raw += String.fromCharCode(bytes[i]);
    return btoa(raw);
  }

  // Канал одной модели. Наружу уходит то же, что ушло бы в настоящее ядро.
  function makeComm(id) {
    var handlers = [];
    var closers = [];
    return {
      comm_id: id,
      target_name: "jupyter.widget",
      kernel: {},
      open: function () { return id; },
      send: function (data, callbacks, metadata, buffers) {
        tell({
          kind: "lab-widget-send",
          comm_id: id,
          data: data,
          buffers: (buffers || []).map(toText),
        });
        return id;
      },
      close: function () {
        tell({ kind: "lab-widget-send", comm_id: id, msg_type: "comm_close", data: {}, buffers: [] });
        return id;
      },
      on_msg: function (handler) { handlers.push(handler); },
      on_close: function (handler) { closers.push(handler); },
      feed: function (message) {
        var list = message.header.msg_type === "comm_close" ? closers : handlers;
        list.forEach(function (handler) { handler(message); });
      },
    };
  }

  function envelope(message) {
    return {
      header: { msg_type: message.msg_type },
      parent_header: {},
      metadata: message.metadata || {},
      content: {
        comm_id: message.comm_id,
        target_name: message.target_name || "jupyter.widget",
        data: message.data || {},
      },
      buffers: (message.buffers || []).map(toBytes),
    };
  }

  // Сообщения применяются строго по очереди: модель обязана достроиться
  // раньше, чем придёт её обновление.
  var queue = Promise.resolve();

  function accept(message) {
    queue = queue
      .then(function () {
        if (message.msg_type === "comm_open") {
          var comm = makeComm(message.comm_id);
          comms[message.comm_id] = comm;
          return manager.handle_comm_open(comm, envelope(message));
        }
        var known = comms[message.comm_id];
        if (known) known.feed(envelope(message));
        return null;
      })
      .catch(function (error) {
        if (window.console) console.warn("виджет:", error);
      });
  }

  function show(modelId) {
    if (shown[modelId]) return;
    shown[modelId] = true;
    queue = queue
      .then(function () { return manager.get_model(modelId); })
      .then(function (model) {
        if (!model) throw new Error("модель не приехала");
        return manager.create_view(model);
      })
      .then(function (view) { return manager.display_view(view, host); })
      .then(function () { measure(); setTimeout(measure, 300); })
      .catch(function (error) { fail("Виджет не отрисовался: " + String(error)); });
  }

  function apply(data) {
    (data.messages || []).forEach(accept);
    if (data.model_id) show(data.model_id);
  }

  function load(callback) {
    var script = document.createElement("script");
    script.src = callback.src;
    script.onload = callback.then;
    script.onerror = function () { fail("Библиотека виджетов не загрузилась."); };
    document.head.appendChild(script);
  }

  function bootWidgets(first) {
    if (manager !== null) { apply(first); return; }
    waiting.push(first);
    if (loading) return;
    loading = true;

    var css = document.createElement("link");
    css.rel = "stylesheet";
    css.href = "WIDGETS_CSS_URL";
    document.head.appendChild(css);

    load({
      src: "REQUIRE_JS_URL",
      then: function () {
        load({
          src: "MANAGER_JS_URL",
          then: function () {
            window.require(["@jupyter-widgets/html-manager"], function (module) {
              manager = new module.HTMLManager();
              waiting.forEach(apply);
              waiting = [];
            }, function (error) {
              fail("Менеджер виджетов не собрался.");
              if (window.console) console.warn("виджет:", error);
            });
          },
        });
      },
    });
  }
`;
