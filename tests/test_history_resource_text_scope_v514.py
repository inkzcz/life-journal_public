"""Replacing a resource must not rewrite code examples or opaque card prose."""
import json
from test_api import SessionLocal  # Initialize only the disposable DB harness.
from app.services.history_resources import rewrite_media_text
OLD='21111111-1111-4111-8111-111111111111'
NEW='31111111-1111-4111-8111-111111111111'
URL='/api/library-media/'+OLD+'/preview'


def test_skipping_real_images_preserves_inline_fenced_and_plain_examples():
    literal='示例UUID '+OLD+'，普通文字路径 '+URL
    inline='`'+URL+'` 与 ``'+URL+'``'
    fence='```text\n!['+OLD+']('+URL+')\n```\n'
    actual='![合成图片]('+URL+' "合成说明")'
    result=rewrite_media_text(literal+'\n\n'+inline+'\n\n'+fence+'\n'+actual,{OLD:None})
    assert literal in result and inline in result and fence in result
    assert actual not in result and result.endswith('[已跳过不可用图片]')


def test_replacing_real_links_does_not_change_a_card_freeform_url_or_code():
    card={'id':'41111111-1111-4111-8111-111111111111','kind':'m','name':'合成电影','fields':{'review':'原文字路径 '+URL},'media_ids':[]}
    opaque=':::lj-entry-v1\n'+json.dumps(card,ensure_ascii=False)+'\n:::\n'
    source=opaque+'\n`'+URL+'`\n\n[下载原图]('+URL+')'
    result=rewrite_media_text(source,{OLD:NEW})
    assert opaque in result and '`'+URL+'`' in result
    assert '[下载原图](/api/library-media/'+NEW+'/preview)' in result
