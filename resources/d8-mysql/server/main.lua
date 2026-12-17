-- d8-mysql: standalone asynchronous MariaDB / MySQL resource for Day8 (oxmysql-style exports).
-- Keeps Day8Core 100% database-agnostic: ORP and any other framework simply `ensure d8-mysql`
-- and call exports['d8-mysql']:query / single / scalar / insert / update / execute / transaction / ready.

local endpoint = (Config.Endpoint or 'http://127.0.0.1:3307'):gsub('/+$', '')
local token = Config.Token or ''
local slowMs = tonumber(Config.SlowQueryMs) or 200
local debugMode = Config.Debug == true

local isReady = false
local readyQueue = {}

local function headers()
    local h = { ['Content-Type'] = 'application/json' }
    if token ~= '' then h['Authorization'] = 'Bearer ' .. token end
    return h
end

local function normalizeArgs(sql, params, cb)
    if type(sql) ~= 'string' or sql:match('^%s*$') then
        error('d8-mysql: SQL query must be a non-empty string', 3)
    end
    if type(params) == 'function' then
        cb = params
        params = nil
    end
    if params ~= nil and type(params) ~= 'table' then
        error('d8-mysql: params must be a table or nil', 3)
    end
    return sql, params, cb
end

local function sendRequest(path, payload, cb, label)
    local body = json.encode(payload)
    local ok, err = pcall(PerformHttpRequest, endpoint .. path, function(status, respBody)
        if status == 0 then
            if cb then cb(nil, 'd8-mysql: bridge unreachable at ' .. endpoint) end
            return
        end
        local decodedOk, data = pcall(json.decode, respBody or '')
        if not decodedOk or type(data) ~= 'table' then
            if cb then cb(nil, 'd8-mysql: invalid JSON response (HTTP ' .. tostring(status) .. ')') end
            return
        end
        if status >= 400 or data.ok == false then
            if cb then cb(nil, tostring(data.error or ('HTTP ' .. tostring(status)))) end
            return
        end
        if type(data.ms) == 'number' and data.ms >= slowMs then
            print(string.format('[d8-mysql] slow %s (%.1f ms): %s', label or 'query', data.ms, tostring(payload.sql or 'transaction'):sub(1, 120)))
        elseif debugMode then
            print(string.format('[d8-mysql] %s (%.1f ms)', label or 'query', tonumber(data.ms) or 0))
        end
        if cb then cb(data, nil) end
    end, 'POST', body, headers())

    if not ok then
        if cb then cb(nil, tostring(err)) end
    end
end

local function run(mode, sql, params, cb)
    sql, params, cb = normalizeArgs(sql, params, cb)
    sendRequest('/query', { mode = mode, sql = sql, params = params }, function(data, err)
        if err then
            if cb then cb(nil, err) end
            return
        end
        if not cb then return end
        if mode == 'query' then
            cb(data.rows or {}, nil)
        elseif mode == 'single' then
            cb(data.row, nil)
        elseif mode == 'scalar' then
            cb(data.value, nil)
        elseif mode == 'insert' then
            cb(data.insertId or 0, nil)
        elseif mode == 'update' then
            cb(data.affectedRows or 0, nil)
        else
            cb({ affectedRows = data.affectedRows or 0, insertId = data.insertId or 0 }, nil)
        end
    end, mode)
end

-- ---- Public exports (oxmysql-style) ----

exports('query', function(sql, params, cb) run('query', sql, params, cb) end)
exports('single', function(sql, params, cb) run('single', sql, params, cb) end)
exports('scalar', function(sql, params, cb) run('scalar', sql, params, cb) end)
exports('insert', function(sql, params, cb) run('insert', sql, params, cb) end)
exports('update', function(sql, params, cb) run('update', sql, params, cb) end)
exports('execute', function(sql, params, cb) run('execute', sql, params, cb) end)

exports('transaction', function(queries, cb)
    if type(queries) ~= 'table' or #queries == 0 then
        error('d8-mysql: transaction expects a non-empty list of { query = "...", values = { ... } }', 2)
    end
    sendRequest('/transaction', { queries = queries }, function(data, err)
        if err then
            if cb then cb(false, err) end
            return
        end
        if cb then cb(true, nil) end
    end, 'transaction')
end)

exports('isReady', function() return isReady end)

exports('ready', function(cb)
    if type(cb) ~= 'function' then return end
    if isReady then
        cb()
    else
        table.insert(readyQueue, cb)
    end
end)

-- Health check on resource start
local function checkHealth()
    local ok, err = pcall(PerformHttpRequest, endpoint .. '/health', function(status, body)
        if status == 200 then
            isReady = true
            print('[d8-mysql] connected to MariaDB bridge at ' .. endpoint)
            local q = readyQueue
            readyQueue = {}
            for _, fn in ipairs(q) do
                local rok, rerr = pcall(fn)
                if not rok then print('[d8-mysql] ready callback error: ' .. tostring(rerr)) end
            end
        else
            print('[d8-mysql] bridge not ready yet (HTTP ' .. tostring(status) .. ') at ' .. endpoint)
        end
    end, 'GET', nil, headers())
    if not ok then
        print('[d8-mysql] health check skipped: ' .. tostring(err))
    end
end

checkHealth()
