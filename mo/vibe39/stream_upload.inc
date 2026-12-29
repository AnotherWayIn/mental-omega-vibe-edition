// SPDX-License-Identifier: GPL-3.0-or-later
/* Keep one cycling upload buffer per frequently updated RGBA texture.
   SDL's Metal backend retains each backing buffer until command completion.
   Partial updates, YUV, render targets and allocation failures keep SDL's
   ordinary path. Everything is encoded on the renderer's own command queue. */
static void *VibeMapFrame(GPU_RenderData *rd, SDL_Texture *texture, const SDL_Rect *rect)
{
    GPU_TextureData *data = (GPU_TextureData *)texture->internal;
    if (texture->format != SDL_PIXELFORMAT_RGBA32 || texture->access == SDL_TEXTUREACCESS_TARGET ||
        data->external_texture || data->vibe_mapped || rect->x || rect->y ||
        rect->w != texture->w || rect->h != texture->h ||
        rect->w < 240 || rect->h < 128 || rect->w > 4096 || rect->h > 2304) {
        return NULL;
    }
    if (!data->vibe_transfer) {
        /* Do not pin memory for immutable artwork or one-shot menu images. */
        if (data->vibe_writes < 2) {
            ++data->vibe_writes;
            return NULL;
        }
        if (data->vibe_writes > 2 || SDL_getenv("MO_SINGLE_USE_TRANSFER")) {
            return NULL;
        }
        SDL_GPUTransferBufferCreateInfo info;
        SDL_zero(info);
        info.usage = SDL_GPU_TRANSFERBUFFERUSAGE_UPLOAD;
        info.size = (Uint32)(4 * rect->w * rect->h);
        data->vibe_transfer = SDL_CreateGPUTransferBuffer(rd->device, &info);
        if (!data->vibe_transfer) {
            ++data->vibe_writes;
            return NULL;
        }
        if (SDL_getenv("MO_TRANSFER_TRACE")) {
            SDL_Log("vibe-stream ready %dx%d access %d", rect->w, rect->h, (int)texture->access);
        }
    }
    /* cycle=true also handles two updates submitted before a previous
       command buffer has retired. The destination texture does not cycle. */
    void *address = SDL_MapGPUTransferBuffer(rd->device, data->vibe_transfer, true);
    if (!address) {
        SDL_ReleaseGPUTransferBuffer(rd->device, data->vibe_transfer);
        data->vibe_transfer = NULL;
        ++data->vibe_writes;
        return NULL;
    }
    data->vibe_mapped = true;
    return address;
}

static void VibeSubmitFrame(GPU_RenderData *rd, SDL_Texture *texture)
{
    GPU_TextureData *data = (GPU_TextureData *)texture->internal;
    SDL_GPUTextureTransferInfo src;
    SDL_GPUTextureRegion dst;
    SDL_zero(src);
    SDL_zero(dst);
    SDL_UnmapGPUTransferBuffer(rd->device, data->vibe_transfer);
    data->vibe_mapped = false;
    src.transfer_buffer = data->vibe_transfer;
    src.pixels_per_row = texture->w;
    src.rows_per_layer = texture->h;
    dst.texture = data->texture;
    dst.w = texture->w;
    dst.h = texture->h;
    dst.d = 1;
    SDL_GPUCopyPass *pass = SDL_BeginGPUCopyPass(rd->state.command_buffer);
    SDL_UploadToGPUTexture(pass, &src, &dst, false);
    SDL_EndGPUCopyPass(pass);
}
