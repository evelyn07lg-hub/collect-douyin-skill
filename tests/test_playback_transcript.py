from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import json
from docx import Document
from douyin_viral_collector import playback_transcript as pt
from douyin_viral_collector import official_text

A='7710971806751952163';B='7619945412647980323';C='7634807136786205961'
def selection(*ids):
    return {'action':'collect_selected_works','posts':[{'url':'https://www.douyin.com/video/'+i,'title':'视频 '+i,'likes':'3.0万'} for i in ids]}

class PlaybackTest(TestCase):
    def test_exact_mapping_preserves_raw_flags_and_skips_partial(self):
        with TemporaryDirectory() as base:
            p=Path(base); (p/f'collect-douyin-{A}-full.webm').write_bytes(b'mocked full record')
            (p/f'collect-douyin-{B}-partial.webm').write_bytes(b'mocked partial record')
            seg={'start':2.4,'text':'今天用了 3 个办法。','words':[{'word':'3','probability':.3}]}
            draft={'raw':'今天用了 3 个办法。','body':'今天用了 3 个办法。','timing':{'segments':[seg]}}
            output=p/'原声.docx'
            with patch.object(pt,'model_is_ready',return_value=True),patch.object(pt,'extract',return_value=draft) as transcribe:
                r=pt.run(selection(A,B,C),p,p,p/'work',output)
            self.assertEqual(r['counts'],{'review_required':1,'incomplete_recording':1,'missing_audio':1})
            self.assertEqual(transcribe.call_count,1)
            self.assertIn(A,transcribe.call_args.args[0]['media'][0])
            self.assertEqual(json.loads(Path(r['evidence']).read_text())[0]['raw_asr'],draft['raw'])
            text=' '.join(v.text for v in Document(output).paragraphs)
            self.assertIn('00:02',text);self.assertIn('未逐句人工确认',text)
            self.assertNotIn('AI 摘要',text)
            with self.assertRaises(ValueError):pt.run(selection(A),p,p,p/'work',output)

    def test_only_runs_official_text_for_owner_opt_in(self):
        with TemporaryDirectory() as base, patch.object(official_text,'get',return_value=('官方可读文本',None)) as command:
            p=Path(base);r=pt.run(selection(A,B),p,p,p/'work',p/'result.docx',official_cli=p/'douyin-open-cli',owned_ids={B})
            self.assertEqual(command.call_count,1)
            self.assertEqual(command.call_args.args[1],B)
            self.assertEqual(r['counts'],{'missing_audio':1,'official_text':1})
    def test_refuses_ambiguous_or_unsuccessful_payload(self):
        with patch.object(official_text.subprocess,'run') as subprocess:
            self.assertIsNone(official_text.get('douyin-open-cli',A,{B})[0])
            subprocess.assert_not_called()
        self.assertIsNone(official_text.parse_response({'ok':False,'data':{'high_quality_text':'wrong'}},A))
        self.assertIsNone(official_text.parse_response({'ok':True,'data':{'data':{'item_id':B,'high_quality_text':'mismatch'}}},A))
        self.assertEqual(official_text.parse_response({'ok':True,'data':{'err_no':0,'data':{'item_id':A,'high_quality_text':'文本'}}},A),'文本')

    def test_word_export_survives_missing_status_and_labels_zero_bodies(self):
        with TemporaryDirectory() as base:
            output=Path(base)/'status-only.docx'
            url='https://www.douyin.com/video/'+A
            pt.export_word([{'title':'有说明的作品','url':url,'likes_display':'3.1万','basis':'未取得原声'},
                            {'title':'处理中断的作品','url':url}],output)
            text=' '.join(p.text for p in Document(output).paragraphs)
            for token in ('无逐字稿','0/2','3.1万','未取得原声','处理状态未记录'):
                self.assertIn(token,text)
