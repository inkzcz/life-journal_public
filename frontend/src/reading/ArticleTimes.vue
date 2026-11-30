<script setup lang="ts">
import {articleInstant,formatArticleTime} from './articleTime'
defineProps<{created?:string|null;modified?:string|null;timezone?:string}>()
</script>
<template><footer v-if="articleInstant(created)||articleInstant(modified)" class="article-times" aria-label="文章创建与修改时间"><span v-if="articleInstant(created)">创建时间 <time :datetime="articleInstant(created)">{{formatArticleTime(created,timezone)}}</time></span><span v-if="articleInstant(modified)">最后修改时间 <time :datetime="articleInstant(modified)">{{formatArticleTime(modified,timezone)}}</time></span></footer></template>
<style scoped>.article-times{display:flex;flex-wrap:wrap;gap:6px 22px;margin:20px 0 10px;color:var(--muted,var(--ui-muted));font-size:12px;line-height:1.7}.article-times span{display:inline-flex;flex-wrap:wrap;gap:6px}.article-times time{font-variant-numeric:tabular-nums}</style>
