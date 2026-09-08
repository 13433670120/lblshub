<!-- `setup` 是 Vue3 的语法糖，`<script setup>`里面的变量、函数，
 **可以直接给 template 模板使用**，不需要额外 return -->
<script setup lang="ts"></script>

<template>
  <main class="app">
    <h1>AI 日志管理平台</h1>
    <p>frontend-vue3 基础骨架运行正常</p>
    <el-button type="primary">Element Plus 已集成</el-button>
  </main>
</template>

<style scoped>
.app {
  max-width: 720px;
  margin: 4rem auto;
  text-align: center;
  font-family: system-ui, sans-serif;
}
</style>
