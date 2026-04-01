const { createApp } = Vue

createApp({
  data() {
    return {
      appTitle: 'CCH / NewAPI Control Center',
      navSections: [
        {
          label: '总览',
          items: [{ key: 'overview', title: '仪表总览', caption: '渠道状态、标签热度、快速入口' }],
        },
        {
          label: '执行',
          items: [{ key: 'sync', title: '同步执行', caption: '从 CCH 同步到 NewAPI' }],
        },
        {
          label: '测试',
          items: [{ key: 'testing', title: '渠道测试', caption: '按模型/标签批量探测 Chat 与 Responses' }],
        },
        {
          label: '维护',
          items: [{ key: 'maintenance', title: '标签维护', caption: '按标签加 group 或删除数据' }],
        },
        {
          label: '追踪',
          items: [
            { key: 'docs', title: '文档视图', caption: 'PRD、实施计划与疑问记录' },
            { key: 'logs', title: '运行日志', caption: '最近执行日志' },
          ],
        },
      ],
      openPanels: [{ key: 'overview', title: '仪表总览' }],
      activePanel: 'overview',
      summary: {},
      tags: [],
      channels: [],
      selectedChannel: null,
      logs: [],
      activeDoc: {},
      banner: { title: '', message: '', kind: '' },
      syncForm: {
        dry_run: true,
        batch_size: 200,
        since: '',
        include_deleted: false,
      },
      syncResult: null,
      testing: {
        matchInput: 'gpt-5.2',
        requestInput: 'gpt-5.2,gpt-5.4',
        tagInput: '',
        active_only: true,
        dry_run: false,
        limit: 10,
        max_concurrency: 20,
        skip_recent_minutes: 0,
      },
      testResult: { results: [] },
      maintenance: {
        tagInput: '',
        groupName: '',
        groupDryRun: false,
        deleteTagInput: '',
        deleteNewapi: true,
        deleteCch: true,
        deleteDryRun: true,
      },
      maintenanceResult: null,
    }
  },
  mounted() {
    this.bootstrap()
  },
  methods: {
    async bootstrap() {
      await Promise.all([this.loadConfig(), this.refreshAll(), this.loadDoc('prd'), this.loadLogs()])
    },
    async loadConfig() {
      const config = await this.fetchJson('/api/config')
      this.appTitle = config.web?.title || this.appTitle
      this.testing.matchInput = (config.testing?.match_models || []).join(',')
      this.testing.requestInput = (config.testing?.request_models || []).join(',')
      this.testing.max_concurrency = config.testing?.max_concurrency || 20
      this.testing.skip_recent_minutes = config.testing?.skip_recent_minutes || 0
    },
    async refreshAll() {
      await Promise.all([this.loadSummary(), this.loadTags(), this.loadChannels()])
    },
    async loadSummary() {
      this.summary = await this.fetchJson('/api/summary')
    },
    async loadTags() {
      this.tags = await this.fetchJson('/api/tags')
    },
    async loadChannels() {
      this.channels = await this.fetchJson('/api/channels')
      if (!this.channels.length) {
        this.selectedChannel = null
        return
      }
      if (!this.selectedChannel) {
        this.selectedChannel = this.channels[0]
        return
      }
      this.selectedChannel =
        this.channels.find((item) => item.id === this.selectedChannel.id) || this.channels[0]
    },
    async loadLogs() {
      const payload = await this.fetchJson('/api/logs?limit=200')
      this.logs = payload.lines || []
    },
    async loadDoc(name) {
      this.activeDoc = await this.fetchJson(`/api/docs/${name}`)
      this.openPanel('docs')
    },
    selectChannel(channel) {
      this.selectedChannel = channel
    },
    openPanel(key) {
      const titleMap = {
        overview: '仪表总览',
        sync: '同步执行',
        testing: '渠道测试',
        maintenance: '标签维护',
        docs: '文档视图',
        logs: '运行日志',
      }
      if (!this.openPanels.find((panel) => panel.key === key)) {
        this.openPanels.push({ key, title: titleMap[key] || key })
      }
      this.activePanel = key
    },
    closePanel(key) {
      if (this.openPanels.length === 1) {
        return
      }
      this.openPanels = this.openPanels.filter((panel) => panel.key !== key)
      if (this.activePanel === key) {
        this.activePanel = this.openPanels[0].key
      }
    },
    async runSync() {
      const payload = {
        dry_run: this.syncForm.dry_run,
        batch_size: this.syncForm.batch_size || null,
        include_deleted: this.syncForm.include_deleted,
        since: this.syncForm.since ? new Date(this.syncForm.since).toISOString() : null,
      }
      this.syncResult = await this.fetchJson('/api/sync/run', { method: 'POST', body: JSON.stringify(payload) })
      await this.refreshAll()
      this.setBanner('同步完成', '同步任务已执行，结果见当前面板。', 'info')
    },
    async runTests() {
      const payload = {
        selected_tags: this.toList(this.testing.tagInput),
        match_models: this.toList(this.testing.matchInput),
        request_models: this.toList(this.testing.requestInput),
        active_only: this.testing.active_only,
        dry_run: this.testing.dry_run,
        limit: this.testing.limit || null,
        max_concurrency: this.testing.max_concurrency || null,
        skip_recent_minutes: this.testing.skip_recent_minutes || 0,
      }
      this.testResult = await this.fetchJson('/api/tests/run', { method: 'POST', body: JSON.stringify(payload) })
      await this.refreshAll()
      this.setBanner('测试完成', `已处理 ${this.testResult.tested || 0} 个渠道。`, 'success')
    },
    async addGroup() {
      const payload = {
        selected_tags: this.toList(this.maintenance.tagInput),
        group_name: this.maintenance.groupName,
        dry_run: this.maintenance.groupDryRun,
      }
      this.maintenanceResult = await this.fetchJson('/api/channels/groups', {
        method: 'POST',
        body: JSON.stringify(payload),
      })
      await this.refreshAll()
      this.setBanner('Group 更新完成', `命中 ${this.maintenanceResult.matched || 0} 条。`, 'success')
    },
    async deleteByTags() {
      const payload = {
        selected_tags: this.toList(this.maintenance.deleteTagInput),
        delete_newapi: this.maintenance.deleteNewapi,
        delete_cch: this.maintenance.deleteCch,
        dry_run: this.maintenance.deleteDryRun,
      }
      this.maintenanceResult = await this.fetchJson('/api/channels/delete', {
        method: 'POST',
        body: JSON.stringify(payload),
      })
      await this.refreshAll()
      this.setBanner('删除任务完成', `命中 ${this.maintenanceResult.matched || 0} 条。`, 'warn')
    },
    async fetchJson(url, options = {}) {
      try {
        const response = await fetch(url, {
          headers: { 'Content-Type': 'application/json' },
          ...options,
        })
        if (!response.ok) {
          const text = await response.text()
          throw new Error(text || `${response.status}`)
        }
        return await response.json()
      } catch (error) {
        this.setBanner('请求失败', error.message || '未知错误', 'error')
        throw error
      }
    },
    setBanner(title, message, kind) {
      this.banner = { title, message, kind }
    },
    toList(value) {
      return value
        .split(',')
        .map((item) => item.trim())
        .filter(Boolean)
    },
    formatJson(value) {
      if (!value) {
        return '暂无结果'
      }
      return JSON.stringify(value, null, 2)
    },
    formatEpoch(value) {
      if (!value) {
        return '-'
      }
      const date = new Date(value * 1000)
      return Number.isNaN(date.getTime()) ? String(value) : date.toLocaleString()
    },
    prettyMaybeJson(value) {
      if (!value) {
        return '暂无'
      }
      try {
        return JSON.stringify(JSON.parse(value), null, 2)
      } catch (error) {
        return value
      }
    },
    parseMaybeJson(value) {
      if (!value) {
        return null
      }
      try {
        return JSON.parse(value)
      } catch (error) {
        return value
      }
    },
    buildExtendedPayload(channel) {
      if (!channel) {
        return null
      }
      return {
        other: this.parseMaybeJson(channel.other),
        other_info: this.parseMaybeJson(channel.other_info),
        settings: this.parseMaybeJson(channel.settings),
        header_override: this.parseMaybeJson(channel.header_override),
      }
    },
  },
}).mount('#app')
