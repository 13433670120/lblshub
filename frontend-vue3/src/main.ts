import { createApp } from 'vue'
import { createPinia } from 'pinia'
import ElementPlus from 'element-plus'
import 'element-plus/dist/index.css'
import App from './App.vue'

const app = createApp(App)

app.use(createPinia())
app.use(ElementPlus)

// 执行、渲染根组件 `App.vue` 的 `<template>`，生成真实浏览器 DOM 节点
// 将生成出来的一整套 DOM，替换 / 放入到 `index.html` 的 `<div id="app"></div>` 内部
app.mount('#app')//# 代表按 id 查找，找页面上 id="app" 的 DOM 元素
