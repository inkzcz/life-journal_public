import {describe,it,expect} from 'vitest'
import {imageInputAccept,imageInputLimit,imageUploadHint,supportedImageFile} from './imageUploads'
describe('shared image ingress hints for file/drag/clipboard callers',()=>{
 it.each(['image/heic','image/heif','image/heic-sequence','image/heif-sequence','image/jpeg','image/png','image/webp'])('accepts %s',type=>{
  expect(supportedImageFile({name:'IMG_2147.HEIC',type})).toBe(true)
  expect(imageInputAccept.split(',')).toContain(type)
 })
 it.each(['IMG_2147.HEIC','photo.heif','photo.JPG'])('handles missing browser MIME for %s',name=>{
  expect(supportedImageFile({name,type:''})).toBe(true)
  expect(supportedImageFile({name,type:'application/octet-stream'})).toBe(true)
 })
 it.each([{name:'x.svg',type:'image/svg+xml'},{name:'x.avif',type:'image/avif'},{name:'x.heic',type:'text/html'},{name:'x.exe',type:''}])('rejects unsupported browser input %o',file=>expect(supportedImageFile(file)).toBe(false))
 it('retains the independent input size limit and explains conversion',()=>{
  expect(imageInputLimit).toBe(10*1024*1024)
  expect(imageUploadHint).toContain('HEIC')
  expect(imageUploadHint).toContain('JPEG')
  expect(imageInputAccept).toContain('.heif')
 })
})
