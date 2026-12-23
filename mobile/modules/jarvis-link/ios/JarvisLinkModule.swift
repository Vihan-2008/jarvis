import ExpoModulesCore
import Foundation

private let lineMost = 8 * 1024 * 1024
private let piece = 64 * 1024

final class LinkProblem: GenericException<String>, @unchecked Sendable {
  override var code: String { "ERR_LINK" }
  override var reason: String { param }
}

/// The link to the owner's computer: one encrypted connection, one stream for each request, answered line by line
/// (the other end is jcc/phone_link.py).
private actor Link {
  private let alpn = Data("jarvis/phone/1".utf8)
  private var endpoint: Endpoint?
  private var secret: Data?
  private var connection: Connection?
  private var peer = ""
  private var opening: Task<Endpoint, Error>?
  private var dialing: Task<Connection, Error>?

  func open(_ key: Data) async throws -> String {
    if let opening { _ = try? await opening.value }
    if let endpoint, !endpoint.isClosed(), secret == key { return String(describing: endpoint.id()) }
    await shut()
    let task = Task { try await Endpoint.bind(options: EndpointOptions(secretKey: key)) }
    opening = task
    defer { opening = nil }
    let made = try await task.value
    endpoint = made
    secret = key
    return String(describing: made.id())
  }

  func shut() async {
    let had = endpoint
    try? connection?.close(errorCode: 0, reason: Data())
    dialing?.cancel()
    dialing = nil
    connection = nil
    endpoint = nil
    // Saying goodbye may wait on a network that is gone: it is given a moment, not more.
    if let had { _ = await within(1.5) { try await had.close(); return true } }
  }

  func connected(_ to: String, _ place: String) async throws -> Connection {
    if let connection, peer == to, connection.closeReason() == nil { return connection }
    if let dialing, peer == to { return try await dialing.value }
    guard let from = endpoint else { throw LinkProblem("The link is not open.") }
    let ident = try EndpointId.fromString(s: to)
    let alpn = self.alpn
    let task = Task { () throws -> Connection in
      if !place.isEmpty, let known = try? EndpointTicket.fromString(str: place).endpointAddr(),
         String(describing: known.id()) == String(describing: ident),
         let made = await within(6, { try await from.connect(addr: known, alpn: alpn) }) { return made }
      if let made = await within(14, { try await from.connect(addr: EndpointAddr(id: ident, relayUrl: nil, addresses: []), alpn: alpn) }) { return made }
      throw LinkProblem("Your computer did not answer.")
    }
    dialing = task
    peer = to
    defer { dialing = nil }
    let made = try await task.value
    connection = made
    return made
  }

  func forget(_ link: Connection) {
    if connection === link { connection = nil }
    try? link.close(errorCode: 0, reason: Data())
  }

  func path() -> String {
    guard let connection, connection.closeReason() == nil, let on = connection.paths().first(where: { $0.isSelected }) else { return "" }
    return on.isRelay ? "relay" : "direct"
  }
}

/// What the work gives, or nothing if it fails or takes longer than this. It answers on time even when the work
/// itself cannot be interrupted.
private func within<T: Sendable>(_ seconds: Double, _ work: @escaping @Sendable () async throws -> T) async -> T? {
  let once = Once<T>()
  return await withCheckedContinuation { waiting in
    once.waiting = waiting
    let task = Task { once.give(try? await work()) }
    Task {
      try? await Task.sleep(nanoseconds: UInt64(seconds * 1_000_000_000))
      if once.give(nil) { task.cancel() }
    }
  }
}

private final class Once<T: Sendable>: @unchecked Sendable {
  private let lock = NSLock()
  var waiting: CheckedContinuation<T?, Never>?

  @discardableResult func give(_ value: T?) -> Bool {
    lock.lock()
    let had = waiting
    waiting = nil
    lock.unlock()
    had?.resume(returning: value)
    return had != nil
  }
}

public final class JarvisLinkModule: Module {
  private let link = Link()
  private var running: [String: Task<Void, Error>] = [:]
  private let lock = NSLock()

  public func definition() -> ModuleDefinition {
    Name("JarvisLink")
    Events("onLine")

    AsyncFunction("open") { (key: Data) async throws -> String in
      try await self.link.open(key)
    }

    AsyncFunction("ask") { (req: String, to: String, place: String, header: String, files: [URL]) async throws in
      let task = Task { try await self.exchange(req, to, place, Data(header.utf8), files) }
      self.keep(req, task)
      defer { self.keep(req, nil) }
      try await task.value
    }

    AsyncFunction("cancel") { (req: String) in
      self.lock.lock()
      let task = self.running[req]
      self.lock.unlock()
      task?.cancel()
    }

    AsyncFunction("path") { () async -> String in await self.link.path() }

    AsyncFunction("close") { () async in await self.link.shut() }
  }

  private func keep(_ req: String, _ task: Task<Void, Error>?) {
    lock.lock()
    running[req] = task
    lock.unlock()
  }

  private func exchange(_ req: String, _ to: String, _ place: String, _ header: Data, _ files: [URL]) async throws {
    let connection = try await link.connected(to, place)
    guard let stream = await within(12, { try await connection.openBi() }) else {
      await link.forget(connection)
      throw LinkProblem("The connection to your computer was lost.")
    }
    let send = stream.send(), receive = stream.recv()
    do {
      try await withTaskCancellationHandler {
        var size = UInt32(header.count).bigEndian
        try await send.writeAll(buf: Data(bytes: &size, count: 4) + header)
        for file in files {
          let input = try FileHandle(forReadingFrom: file)
          defer { try? input.close() }
          while let part = try input.read(upToCount: piece), !part.isEmpty { try await send.writeAll(buf: part) }
        }
        try await send.finish()
        var line = Data()
        while true {
          try Task.checkCancellation()
          let part = try await receive.read(sizeLimit: UInt32(piece))
          if part.isEmpty { break }
          line.append(part)
          while let end = line.firstIndex(of: 10) {
            sendEvent("onLine", ["req": req, "line": String(decoding: line[line.startIndex..<end], as: UTF8.self)])
            line = Data(line[line.index(after: end)...])
          }
          if line.count > lineMost { throw LinkProblem("Your computer sent more than this app can read.") }
        }
        sendEvent("onLine", ["req": req, "line": ""])  // (over: nothing more comes)
      } onCancel: {
        Task { try? await receive.stop(errorCode: 0) }
      }
    } catch let problem as LinkProblem {
      throw problem
    } catch {
      if Task.isCancelled { throw CancellationError() }
      if connection.closeReason() != nil { await link.forget(connection) }
      throw LinkProblem("The connection to your computer was lost.")
    }
  }
}
