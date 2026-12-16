/*
** EPITECH PROJECT, 2025
** video-code
** File description:
** Video
*/

#pragma once

#include <vulkan/vulkan.h>

#include <functional>
#include <opencv2/videoio.hpp>

#include "input/media/PlaybackMap.hpp"
#include "input/shape/BezierPath.hpp"

class Video final : public BezierPath
{
public:

    Video(json::object_t&& args);
    ~Video() override = default;

    Mesh    getMesh(const Metadata& meta, const Config& config) override;
    cv::Mat getFrameAt(size_t index);

    const cv::Mat& currentFrame() const { return _currentFrame; }

    void setDescriptor(VkDescriptorSet d) { _descriptor = d; }

    void setReuploadFn(std::function<void(const cv::Mat&)> fn) { _reupload = std::move(fn); }

    // What the mux needs to carry this video's own sound: the file, the source
    // frames the picture skips, and the rate those frames are counted in.
    std::string filepath() const { return _baseArgs.at("filepath").get<std::string>(); }

    const std::vector<std::pair<size_t, size_t>>& cuts() const { return _playback.cuts; }

    // Where the picture holds: (playback frame, frames held), sorted. The sound
    // is silent over the same frames so the two stay together after a hold.
    const std::vector<std::pair<size_t, size_t>>& holds() const { return _playback.holds; }

    double sourceFps() const { return _video.get(cv::CAP_PROP_FPS); }

    size_t _nbFrame{0};
    size_t _playbackLength{0}; // _nbFrame minus all cut ranges, plus every hold — what Core sees as this Video's contribution to the timeline
    size_t _origin{0};         // the film frame the script put this clip on: playback counts from there, not from frame 0

protected:

    bool isTextured() const override { return true; }

    VkDescriptorSet textureDescriptor() const override { return _descriptor; }

private:

    cv::VideoCapture                    _video;
    cv::Mat                             _currentFrame;
    size_t                              _lastIndex{SIZE_MAX};
    VkDescriptorSet                     _descriptor{VK_NULL_HANDLE};
    std::function<void(const cv::Mat&)> _reupload;
    PlaybackMap                         _playback; // cuts, ramps, holds, origin: the source frame at a film frame, shared with the timeline's thumbnails
};
