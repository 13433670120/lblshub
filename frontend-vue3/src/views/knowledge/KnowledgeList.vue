<script setup lang="ts">
import { onMounted, onUnmounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox, type UploadFile, type UploadInstance, type UploadRequestOptions } from 'element-plus'
import { Refresh, Upload, UploadFilled } from '@element-plus/icons-vue'
import {
  deleteKnowledgeFile,
  pageKnowledgeFile,
  uploadKnowledgeFile,
  type KnowledgeFileQueryParams
} from '@/api/knowledgeFile'
import { formatDateTime } from '@/utils/datetime'
import type { KnowledgeFile } from '@/types'

// ---------- 列表 + 分页 + 筛选 ----------
const list = ref<KnowledgeFile[]>([])
const loading = ref(false)
const total = ref(0)
const pageNum = ref(1)
const pageSize = ref(10)
const keyword = ref('')
const statusFilter = ref('')

const STATUS_OPTIONS = [
  { label: '待解析', value: 'PENDING' },
  { label: '解析中', value: 'PARSING' },
  { label: '已完成', value: 'DONE' },
  { label: '失败', value: 'FAILED' }
]

function buildParams(): KnowledgeFileQueryParams {
  const params: KnowledgeFileQueryParams = { pageNum: pageNum.value, pageSize: pageSize.value }
  if (keyword.value.trim()) params.fileName = keyword.value.trim()
  if (statusFilter.value) params.status = statusFilter.value
  return params
}

async function loadList(silent = false) {
  if (!silent) loading.value = true
  try {
    const res = await pageKnowledgeFile(buildParams())
    list.value = res.records
    total.value = res.total
  } catch {
    // 错误已由响应拦截器统一提示
  } finally {
    if (!silent) loading.value = false
    syncPolling()
  }
}

// ---------- 解析状态轮询（异步解析） ----------
// 只在列表存在 PENDING/PARSING 条目时轮询刷新，DONE/FAILED 即停，避免无限轮询
const POLL_INTERVAL = 3000
let pollTimer: ReturnType<typeof setInterval> | null = null

function startPolling() {
  if (pollTimer) return
  pollTimer = setInterval(() => {
    if (!list.value.some((f) => f.status === 'PENDING' || f.status === 'PARSING')) {
      stopPolling()
      return
    }
    loadList(true)
  }, POLL_INTERVAL)
}

function stopPolling() {
  if (pollTimer) {
    clearInterval(pollTimer)
    pollTimer = null
  }
}

function syncPolling() {
  if (list.value.some((f) => f.status === 'PENDING' || f.status === 'PARSING')) startPolling()
  else stopPolling()
}

// 筛选 debounce
let searchTimer: ReturnType<typeof setTimeout> | null = null
function onKeywordChange() {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(() => {
    pageNum.value = 1
    loadList()
  }, 300)
}

function onStatusChange() {
  pageNum.value = 1
  loadList()
}

function handlePageChange(p: number) {
  pageNum.value = p
  loadList()
}

function handleSizeChange(s: number) {
  pageSize.value = s
  pageNum.value = 1
  loadList()
}

// ---------- 上传 ----------
const uploadVisible = ref(false)
const uploading = ref(false)
const uploadForm = reactive({ category: '' })
// 关闭自动上传：选完文件先存到列表里展示，用户点「确认上传」再真正走 handleUpload
const uploadRef = ref<UploadInstance>()
// uploadFiles 不是 UploadInstance 暴露的字段，用 on-change / on-remove 手动维护「是否已选择文件」
const hasFile = ref(false)

function onFileChange(_file: UploadFile, files: UploadFile[]) {
  hasFile.value = files.length > 0
}

function onFileRemove(_file: UploadFile, files: UploadFile[]) {
  hasFile.value = files.length > 0
}

function handleExceed() {
  ElMessage.warning('一次只能上传一个文件')
}

function handleConfirmUpload() {
  if (!hasFile.value) {
    ElMessage.warning('请先选择文件')
    return
  }
  // 触发 el-upload 对 status==='ready' 的文件执行 http-request（即 handleUpload）
  uploadRef.value?.submit()
}

function openUpload() {
  uploadForm.category = ''
  hasFile.value = false
  uploadVisible.value = true
}

// 前端先做类型/大小校验给即时反馈，后端 FileService 会再做一次权威校验
function beforeUpload(file: File) {
  const allowed = ['pdf', 'docx', 'md', 'txt']
  const ext = (file.name.split('.').pop() || '').toLowerCase()
  if (!allowed.includes(ext)) {
    ElMessage.error('仅支持 pdf / docx / md / txt 格式')
    return false
  }
  if (file.size > 10 * 1024 * 1024) {
    ElMessage.error('文件大小不能超过 10MB')
    return false
  }
  return true
}

// 自定义上传：走封装的 axios（自动注入 token、统一解包 Result），而非 el-upload 自身 XHR
async function handleUpload(options: UploadRequestOptions) {
  uploading.value = true
  try {
    const vo = await uploadKnowledgeFile(options.file as File, uploadForm.category.trim() || undefined)
    options.onSuccess(vo)
    ElMessage.success('上传成功，开始解析')
    uploadVisible.value = false
    // 新文件一定是 PENDING，清掉状态筛选保证它能立即显示在列表里
    statusFilter.value = ''
    pageNum.value = 1
    await loadList()
  } catch (e) {
    options.onError(e as Parameters<typeof options.onError>[0])
    // 错误信息已由响应拦截器统一 ElMessage 提示
  } finally {
    uploading.value = false
  }
}

// ---------- 删除 ----------
async function handleDelete(row: KnowledgeFile) {
  try {
    await ElMessageBox.confirm(`确定删除文档「${row.fileName}」吗？将同步清理本地文件。`, '删除确认', {
      confirmButtonText: '删除',
      cancelButtonText: '取消',
      type: 'warning'
    })
  } catch {
    return
  }
  try {
    await deleteKnowledgeFile(row.id)
    ElMessage.success('删除成功')
    loadList()
  } catch {
    // 错误已由响应拦截器统一提示
  }
}

// ---------- 展示辅助 ----------
function statusLabel(status: string): string {
  const map: Record<string, string> = { PENDING: '待解析', PARSING: '解析中', DONE: '已完成', FAILED: '失败' }
  return map[status] || status
}

function statusTagType(status: string): 'info' | 'warning' | 'success' | 'danger' {
  const map: Record<string, 'info' | 'warning' | 'success' | 'danger'> = {
    PENDING: 'info',
    PARSING: 'warning',
    DONE: 'success',
    FAILED: 'danger'
  }
  return map[status] || 'info'
}

function formatFileSize(bytes?: number | null): string {
  if (bytes == null || bytes < 0) return '—'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(2)} MB`
}

onMounted(() => loadList())
onUnmounted(stopPolling)
</script>

<template>
  <div class="knowledge-page">
    <div class="toolbar">
      <div class="filters">
        <el-input
          v-model="keyword"
          placeholder="按文件名搜索"
          clearable
          style="width: 220px"
          @input="onKeywordChange"
          @clear="onKeywordChange"
        />
        <el-select v-model="statusFilter" placeholder="解析状态" clearable style="width: 140px" @change="onStatusChange">
          <el-option v-for="o in STATUS_OPTIONS" :key="o.value" :label="o.label" :value="o.value" />
        </el-select>
        <el-button :icon="Refresh" @click="loadList()">刷新</el-button>
      </div>
      <el-button type="primary" :icon="Upload" @click="openUpload">上传文档</el-button>
    </div>

    <el-table v-loading="loading" :data="list" stripe empty-text="暂无文档">
      <el-table-column prop="fileName" label="文件名" min-width="220" show-overflow-tooltip />
      <el-table-column label="类型" width="90">
        <template #default="{ row }">{{ row.fileType ? row.fileType.toUpperCase() : '—' }}</template>
      </el-table-column>
      <el-table-column label="大小" width="100">
        <template #default="{ row }">{{ formatFileSize(row.fileSize) }}</template>
      </el-table-column>
      <el-table-column label="解析状态" width="170">
        <template #default="{ row }">
          <el-tag :type="statusTagType(row.status)" size="small">{{ statusLabel(row.status) }}</el-tag>
          <div v-if="row.status === 'FAILED' && row.errMsg" class="cell-err" :title="row.errMsg">{{ row.errMsg }}</div>
        </template>
      </el-table-column>
      <el-table-column label="分块数" width="90">
        <template #default="{ row }">{{ row.status === 'DONE' ? row.chunkCount : '—' }}</template>
      </el-table-column>
      <el-table-column label="分类" width="120">
        <template #default="{ row }">{{ row.category || '—' }}</template>
      </el-table-column>
      <el-table-column label="上传时间" width="170">
        <template #default="{ row }">{{ formatDateTime(row.createTime) }}</template>
      </el-table-column>
      <el-table-column label="操作" width="90" fixed="right">
        <template #default="{ row }">
          <el-button link type="danger" @click="handleDelete(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-pagination
      class="pagination"
      background
      layout="total, sizes, prev, pager, next"
      :total="total"
      :current-page="pageNum"
      :page-size="pageSize"
      :page-sizes="[10, 20, 50]"
      @current-change="handlePageChange"
      @size-change="handleSizeChange"
    />

    <el-dialog v-model="uploadVisible" title="上传文档" width="540px" :close-on-click-modal="false" destroy-on-close>
      <el-form label-width="70px">
        <el-form-item label="分类">
          <el-input
            v-model="uploadForm.category"
            maxlength="64"
            placeholder="可选，如：后端 / 前端 / 数据库"
            clearable
          />
        </el-form-item>
        <el-form-item label="文件">
          <el-upload
            ref="uploadRef"
            drag
            class="upload-area"
            :http-request="handleUpload"
            :before-upload="beforeUpload"
            :auto-upload="false"
            :limit="1"
            :show-file-list="true"
            :disabled="uploading"
            accept=".pdf,.docx,.md,.txt"
            :on-change="onFileChange"
            :on-remove="onFileRemove"
            :on-exceed="handleExceed"
          >
            <el-icon class="el-icon--upload"><UploadFilled /></el-icon>
            <div class="el-upload__text">将文件拖到此处，或<em>点击选择</em></div>
            <template #tip>
              <div class="el-upload__tip">仅支持 pdf / docx / md / txt，单个文件不超过 10MB；选择后点击「确认上传」开始解析</div>
            </template>
          </el-upload>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="uploadVisible = false">取消</el-button>
        <el-button type="primary" :loading="uploading" :disabled="!hasFile" @click="handleConfirmUpload">确认上传</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.knowledge-page {
  padding: 16px;
}
.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 16px;
  flex-wrap: wrap;
  gap: 12px;
}
.filters {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}
.pagination {
  margin-top: 16px;
  justify-content: flex-end;
}
.cell-err {
  color: #f56c6c;
  font-size: 12px;
  margin-top: 4px;
  max-width: 160px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.upload-area {
  width: 100%;
}
</style>
