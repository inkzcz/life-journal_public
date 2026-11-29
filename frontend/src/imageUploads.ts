/** Input hints only. The server identifies bytes and enforces independent limits. */
export const imageInputAccept='image/jpeg,image/png,image/webp,image/heic,image/heif,image/heic-sequence,image/heif-sequence,.heic,.heif'
export const imageUploadHint='请选择10MB以内的静态JPG、PNG、WebP、HEIC或HEIF图片；HEIC/HEIF本地转换为JPEG，超2000万像素在安全范围内等比例缩小'
export const imageInputLimit=10*1024*1024
export function supportedImageFile(file:Pick<File,'type'|'name'>){
 const type=file.type.toLowerCase()
 return ['image/jpeg','image/png','image/webp','image/heic','image/heif','image/heic-sequence','image/heif-sequence'].includes(type)||(!type||type==='application/octet-stream')&&/\.(?:jpe?g|png|webp|heic|heif)$/i.test(file.name)
}
