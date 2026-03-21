#!/usr/bin/env python3
"""Auto-generated validation script for ProducerConfig."""
import sys
sys.path.insert(0, '.')
from producer.config import ProducerConfig

def validate():
    config = ProducerConfig()
    errors = []

    # Validate yolo_model_path
    if not hasattr(config, 'yolo_model_path'):
        errors.append('Missing field: yolo_model_path')
    # Validate plate_class_id
    if not hasattr(config, 'plate_class_id'):
        errors.append('Missing field: plate_class_id')
    elif not isinstance(config.plate_class_id, int):
        errors.append(f'plate_class_id should be int, got {type(config.plate_class_id)}')
    # Validate input_size
    if not hasattr(config, 'input_size'):
        errors.append('Missing field: input_size')
    elif not isinstance(config.input_size, int):
        errors.append(f'input_size should be int, got {type(config.input_size)}')
    # Validate conf_threshold
    if not hasattr(config, 'conf_threshold'):
        errors.append('Missing field: conf_threshold')
    elif not isinstance(config.conf_threshold, (int, float)):
        errors.append(f'conf_threshold should be numeric, got {type(config.conf_threshold)}')
    # Validate iou_threshold
    if not hasattr(config, 'iou_threshold'):
        errors.append('Missing field: iou_threshold')
    elif not isinstance(config.iou_threshold, (int, float)):
        errors.append(f'iou_threshold should be numeric, got {type(config.iou_threshold)}')
    # Validate device
    if not hasattr(config, 'device'):
        errors.append('Missing field: device')
    # Validate max_detections
    if not hasattr(config, 'max_detections'):
        errors.append('Missing field: max_detections')
    elif not isinstance(config.max_detections, int):
        errors.append(f'max_detections should be int, got {type(config.max_detections)}')
    # Validate warmup_runs
    if not hasattr(config, 'warmup_runs'):
        errors.append('Missing field: warmup_runs')
    elif not isinstance(config.warmup_runs, int):
        errors.append(f'warmup_runs should be int, got {type(config.warmup_runs)}')
    # Validate corner_cnn_enabled
    if not hasattr(config, 'corner_cnn_enabled'):
        errors.append('Missing field: corner_cnn_enabled')
    # Validate corner_cnn_model_path
    if not hasattr(config, 'corner_cnn_model_path'):
        errors.append('Missing field: corner_cnn_model_path')
    # Validate corner_cnn_input_h
    if not hasattr(config, 'corner_cnn_input_h'):
        errors.append('Missing field: corner_cnn_input_h')
    elif not isinstance(config.corner_cnn_input_h, int):
        errors.append(f'corner_cnn_input_h should be int, got {type(config.corner_cnn_input_h)}')
    # Validate corner_cnn_input_w
    if not hasattr(config, 'corner_cnn_input_w'):
        errors.append('Missing field: corner_cnn_input_w')
    elif not isinstance(config.corner_cnn_input_w, int):
        errors.append(f'corner_cnn_input_w should be int, got {type(config.corner_cnn_input_w)}')
    # Validate corner_cnn_confidence_threshold
    if not hasattr(config, 'corner_cnn_confidence_threshold'):
        errors.append('Missing field: corner_cnn_confidence_threshold')
    elif not isinstance(config.corner_cnn_confidence_threshold, (int, float)):
        errors.append(f'corner_cnn_confidence_threshold should be numeric, got {type(config.corner_cnn_confidence_threshold)}')
    # Validate corner_cnn_device
    if not hasattr(config, 'corner_cnn_device'):
        errors.append('Missing field: corner_cnn_device')
    # Validate frame_sample_interval_ms
    if not hasattr(config, 'frame_sample_interval_ms'):
        errors.append('Missing field: frame_sample_interval_ms')
    elif not isinstance(config.frame_sample_interval_ms, (int, float)):
        errors.append(f'frame_sample_interval_ms should be numeric, got {type(config.frame_sample_interval_ms)}')
    # Validate tracking_alpha
    if not hasattr(config, 'tracking_alpha'):
        errors.append('Missing field: tracking_alpha')
    elif not isinstance(config.tracking_alpha, (int, float)):
        errors.append(f'tracking_alpha should be numeric, got {type(config.tracking_alpha)}')
    # Validate tracking_beta
    if not hasattr(config, 'tracking_beta'):
        errors.append('Missing field: tracking_beta')
    elif not isinstance(config.tracking_beta, (int, float)):
        errors.append(f'tracking_beta should be numeric, got {type(config.tracking_beta)}')
    # Validate iou_threshold_confirmed
    if not hasattr(config, 'iou_threshold_confirmed'):
        errors.append('Missing field: iou_threshold_confirmed')
    elif not isinstance(config.iou_threshold_confirmed, (int, float)):
        errors.append(f'iou_threshold_confirmed should be numeric, got {type(config.iou_threshold_confirmed)}')
    # Validate iou_threshold_tentative
    if not hasattr(config, 'iou_threshold_tentative'):
        errors.append('Missing field: iou_threshold_tentative')
    elif not isinstance(config.iou_threshold_tentative, (int, float)):
        errors.append(f'iou_threshold_tentative should be numeric, got {type(config.iou_threshold_tentative)}')
    # Validate min_hits
    if not hasattr(config, 'min_hits'):
        errors.append('Missing field: min_hits')
    elif not isinstance(config.min_hits, int):
        errors.append(f'min_hits should be int, got {type(config.min_hits)}')
    # Validate max_frames_lost
    if not hasattr(config, 'max_frames_lost'):
        errors.append('Missing field: max_frames_lost')
    elif not isinstance(config.max_frames_lost, int):
        errors.append(f'max_frames_lost should be int, got {type(config.max_frames_lost)}')
    # Validate min_bbox_width
    if not hasattr(config, 'min_bbox_width'):
        errors.append('Missing field: min_bbox_width')
    elif not isinstance(config.min_bbox_width, int):
        errors.append(f'min_bbox_width should be int, got {type(config.min_bbox_width)}')
    # Validate min_bbox_height
    if not hasattr(config, 'min_bbox_height'):
        errors.append('Missing field: min_bbox_height')
    elif not isinstance(config.min_bbox_height, int):
        errors.append(f'min_bbox_height should be int, got {type(config.min_bbox_height)}')
    # Validate min_aspect_ratio
    if not hasattr(config, 'min_aspect_ratio'):
        errors.append('Missing field: min_aspect_ratio')
    elif not isinstance(config.min_aspect_ratio, (int, float)):
        errors.append(f'min_aspect_ratio should be numeric, got {type(config.min_aspect_ratio)}')
    # Validate max_aspect_ratio
    if not hasattr(config, 'max_aspect_ratio'):
        errors.append('Missing field: max_aspect_ratio')
    elif not isinstance(config.max_aspect_ratio, (int, float)):
        errors.append(f'max_aspect_ratio should be numeric, got {type(config.max_aspect_ratio)}')
    # Validate max_velocity_change_ratio
    if not hasattr(config, 'max_velocity_change_ratio'):
        errors.append('Missing field: max_velocity_change_ratio')
    elif not isinstance(config.max_velocity_change_ratio, (int, float)):
        errors.append(f'max_velocity_change_ratio should be numeric, got {type(config.max_velocity_change_ratio)}')
    # Validate max_velocity_change_abs
    if not hasattr(config, 'max_velocity_change_abs'):
        errors.append('Missing field: max_velocity_change_abs')
    elif not isinstance(config.max_velocity_change_abs, (int, float)):
        errors.append(f'max_velocity_change_abs should be numeric, got {type(config.max_velocity_change_abs)}')
    # Validate enable_lk_motion
    if not hasattr(config, 'enable_lk_motion'):
        errors.append('Missing field: enable_lk_motion')
    # Validate lk_max_corners
    if not hasattr(config, 'lk_max_corners'):
        errors.append('Missing field: lk_max_corners')
    elif not isinstance(config.lk_max_corners, int):
        errors.append(f'lk_max_corners should be int, got {type(config.lk_max_corners)}')
    # Validate lk_quality_level
    if not hasattr(config, 'lk_quality_level'):
        errors.append('Missing field: lk_quality_level')
    elif not isinstance(config.lk_quality_level, (int, float)):
        errors.append(f'lk_quality_level should be numeric, got {type(config.lk_quality_level)}')
    # Validate lk_min_distance
    if not hasattr(config, 'lk_min_distance'):
        errors.append('Missing field: lk_min_distance')
    elif not isinstance(config.lk_min_distance, int):
        errors.append(f'lk_min_distance should be int, got {type(config.lk_min_distance)}')
    # Validate lk_win_size
    if not hasattr(config, 'lk_win_size'):
        errors.append('Missing field: lk_win_size')
    elif not isinstance(config.lk_win_size, int):
        errors.append(f'lk_win_size should be int, got {type(config.lk_win_size)}')
    # Validate lk_max_level
    if not hasattr(config, 'lk_max_level'):
        errors.append('Missing field: lk_max_level')
    elif not isinstance(config.lk_max_level, int):
        errors.append(f'lk_max_level should be int, got {type(config.lk_max_level)}')
    # Validate lk_max_frame_skip
    if not hasattr(config, 'lk_max_frame_skip'):
        errors.append('Missing field: lk_max_frame_skip')
    elif not isinstance(config.lk_max_frame_skip, int):
        errors.append(f'lk_max_frame_skip should be int, got {type(config.lk_max_frame_skip)}')
    # Validate lk_reenable_delay_frames
    if not hasattr(config, 'lk_reenable_delay_frames'):
        errors.append('Missing field: lk_reenable_delay_frames')
    elif not isinstance(config.lk_reenable_delay_frames, int):
        errors.append(f'lk_reenable_delay_frames should be int, got {type(config.lk_reenable_delay_frames)}')
    # Validate crop_padding_ratio
    if not hasattr(config, 'crop_padding_ratio'):
        errors.append('Missing field: crop_padding_ratio')
    elif not isinstance(config.crop_padding_ratio, (int, float)):
        errors.append(f'crop_padding_ratio should be numeric, got {type(config.crop_padding_ratio)}')
    # Validate crop_padding_min_px
    if not hasattr(config, 'crop_padding_min_px'):
        errors.append('Missing field: crop_padding_min_px')
    elif not isinstance(config.crop_padding_min_px, int):
        errors.append(f'crop_padding_min_px should be int, got {type(config.crop_padding_min_px)}')
    # Validate crop_adaptive_resize_threshold
    if not hasattr(config, 'crop_adaptive_resize_threshold'):
        errors.append('Missing field: crop_adaptive_resize_threshold')
    elif not isinstance(config.crop_adaptive_resize_threshold, int):
        errors.append(f'crop_adaptive_resize_threshold should be int, got {type(config.crop_adaptive_resize_threshold)}')
    # Validate crop_min_width
    if not hasattr(config, 'crop_min_width'):
        errors.append('Missing field: crop_min_width')
    elif not isinstance(config.crop_min_width, int):
        errors.append(f'crop_min_width should be int, got {type(config.crop_min_width)}')
    # Validate crop_min_height
    if not hasattr(config, 'crop_min_height'):
        errors.append('Missing field: crop_min_height')
    elif not isinstance(config.crop_min_height, int):
        errors.append(f'crop_min_height should be int, got {type(config.crop_min_height)}')
    # Validate fast_quality_enabled
    if not hasattr(config, 'fast_quality_enabled'):
        errors.append('Missing field: fast_quality_enabled')
    # Validate fast_quality_gradient_histogram_bins
    if not hasattr(config, 'fast_quality_gradient_histogram_bins'):
        errors.append('Missing field: fast_quality_gradient_histogram_bins')
    elif not isinstance(config.fast_quality_gradient_histogram_bins, int):
        errors.append(f'fast_quality_gradient_histogram_bins should be int, got {type(config.fast_quality_gradient_histogram_bins)}')
    # Validate fast_quality_spatial_quadrants
    if not hasattr(config, 'fast_quality_spatial_quadrants'):
        errors.append('Missing field: fast_quality_spatial_quadrants')
    elif not isinstance(config.fast_quality_spatial_quadrants, int):
        errors.append(f'fast_quality_spatial_quadrants should be int, got {type(config.fast_quality_spatial_quadrants)}')
    # Validate fast_quality_h_metrics
    if not hasattr(config, 'fast_quality_h_metrics'):
        errors.append('Missing field: fast_quality_h_metrics')
    elif not isinstance(config.fast_quality_h_metrics, int):
        errors.append(f'fast_quality_h_metrics should be int, got {type(config.fast_quality_h_metrics)}')
    # Validate fast_quality_w_metrics
    if not hasattr(config, 'fast_quality_w_metrics'):
        errors.append('Missing field: fast_quality_w_metrics')
    elif not isinstance(config.fast_quality_w_metrics, int):
        errors.append(f'fast_quality_w_metrics should be int, got {type(config.fast_quality_w_metrics)}')
    # Validate fast_quality_h_thumb
    if not hasattr(config, 'fast_quality_h_thumb'):
        errors.append('Missing field: fast_quality_h_thumb')
    elif not isinstance(config.fast_quality_h_thumb, int):
        errors.append(f'fast_quality_h_thumb should be int, got {type(config.fast_quality_h_thumb)}')
    # Validate fast_quality_w_thumb
    if not hasattr(config, 'fast_quality_w_thumb'):
        errors.append('Missing field: fast_quality_w_thumb')
    elif not isinstance(config.fast_quality_w_thumb, int):
        errors.append(f'fast_quality_w_thumb should be int, got {type(config.fast_quality_w_thumb)}')
    # Validate fast_quality_focus_min
    if not hasattr(config, 'fast_quality_focus_min'):
        errors.append('Missing field: fast_quality_focus_min')
    elif not isinstance(config.fast_quality_focus_min, (int, float)):
        errors.append(f'fast_quality_focus_min should be numeric, got {type(config.fast_quality_focus_min)}')
    # Validate fast_quality_contrast_min
    if not hasattr(config, 'fast_quality_contrast_min'):
        errors.append('Missing field: fast_quality_contrast_min')
    elif not isinstance(config.fast_quality_contrast_min, (int, float)):
        errors.append(f'fast_quality_contrast_min should be numeric, got {type(config.fast_quality_contrast_min)}')
    # Validate fast_quality_band_edge_min
    if not hasattr(config, 'fast_quality_band_edge_min'):
        errors.append('Missing field: fast_quality_band_edge_min')
    elif not isinstance(config.fast_quality_band_edge_min, (int, float)):
        errors.append(f'fast_quality_band_edge_min should be numeric, got {type(config.fast_quality_band_edge_min)}')
    # Validate fast_quality_bright_min
    if not hasattr(config, 'fast_quality_bright_min'):
        errors.append('Missing field: fast_quality_bright_min')
    elif not isinstance(config.fast_quality_bright_min, (int, float)):
        errors.append(f'fast_quality_bright_min should be numeric, got {type(config.fast_quality_bright_min)}')
    # Validate fast_quality_bright_max
    if not hasattr(config, 'fast_quality_bright_max'):
        errors.append('Missing field: fast_quality_bright_max')
    elif not isinstance(config.fast_quality_bright_max, (int, float)):
        errors.append(f'fast_quality_bright_max should be numeric, got {type(config.fast_quality_bright_max)}')
    # Validate fast_quality_over_exposed_max
    if not hasattr(config, 'fast_quality_over_exposed_max'):
        errors.append('Missing field: fast_quality_over_exposed_max')
    elif not isinstance(config.fast_quality_over_exposed_max, (int, float)):
        errors.append(f'fast_quality_over_exposed_max should be numeric, got {type(config.fast_quality_over_exposed_max)}')
    # Validate fast_quality_under_exposed_max
    if not hasattr(config, 'fast_quality_under_exposed_max'):
        errors.append('Missing field: fast_quality_under_exposed_max')
    elif not isinstance(config.fast_quality_under_exposed_max, (int, float)):
        errors.append(f'fast_quality_under_exposed_max should be numeric, got {type(config.fast_quality_under_exposed_max)}')
    # Validate fast_quality_bright_target
    if not hasattr(config, 'fast_quality_bright_target'):
        errors.append('Missing field: fast_quality_bright_target')
    elif not isinstance(config.fast_quality_bright_target, (int, float)):
        errors.append(f'fast_quality_bright_target should be numeric, got {type(config.fast_quality_bright_target)}')
    # Validate fast_quality_bright_tol
    if not hasattr(config, 'fast_quality_bright_tol'):
        errors.append('Missing field: fast_quality_bright_tol')
    elif not isinstance(config.fast_quality_bright_tol, (int, float)):
        errors.append(f'fast_quality_bright_tol should be numeric, got {type(config.fast_quality_bright_tol)}')
    # Validate fast_quality_over_threshold
    if not hasattr(config, 'fast_quality_over_threshold'):
        errors.append('Missing field: fast_quality_over_threshold')
    elif not isinstance(config.fast_quality_over_threshold, (int, float)):
        errors.append(f'fast_quality_over_threshold should be numeric, got {type(config.fast_quality_over_threshold)}')
    # Validate fast_quality_under_threshold
    if not hasattr(config, 'fast_quality_under_threshold'):
        errors.append('Missing field: fast_quality_under_threshold')
    elif not isinstance(config.fast_quality_under_threshold, (int, float)):
        errors.append(f'fast_quality_under_threshold should be numeric, got {type(config.fast_quality_under_threshold)}')
    # Validate fast_quality_band_top_frac
    if not hasattr(config, 'fast_quality_band_top_frac'):
        errors.append('Missing field: fast_quality_band_top_frac')
    elif not isinstance(config.fast_quality_band_top_frac, (int, float)):
        errors.append(f'fast_quality_band_top_frac should be numeric, got {type(config.fast_quality_band_top_frac)}')
    # Validate fast_quality_band_bottom_frac
    if not hasattr(config, 'fast_quality_band_bottom_frac'):
        errors.append('Missing field: fast_quality_band_bottom_frac')
    elif not isinstance(config.fast_quality_band_bottom_frac, (int, float)):
        errors.append(f'fast_quality_band_bottom_frac should be numeric, got {type(config.fast_quality_band_bottom_frac)}')
    # Validate fast_quality_focus_good
    if not hasattr(config, 'fast_quality_focus_good'):
        errors.append('Missing field: fast_quality_focus_good')
    elif not isinstance(config.fast_quality_focus_good, (int, float)):
        errors.append(f'fast_quality_focus_good should be numeric, got {type(config.fast_quality_focus_good)}')
    # Validate fast_quality_contrast_good
    if not hasattr(config, 'fast_quality_contrast_good'):
        errors.append('Missing field: fast_quality_contrast_good')
    elif not isinstance(config.fast_quality_contrast_good, (int, float)):
        errors.append(f'fast_quality_contrast_good should be numeric, got {type(config.fast_quality_contrast_good)}')
    # Validate fast_quality_band_edge_good
    if not hasattr(config, 'fast_quality_band_edge_good'):
        errors.append('Missing field: fast_quality_band_edge_good')
    elif not isinstance(config.fast_quality_band_edge_good, (int, float)):
        errors.append(f'fast_quality_band_edge_good should be numeric, got {type(config.fast_quality_band_edge_good)}')
    # Validate fast_quality_w_focus
    if not hasattr(config, 'fast_quality_w_focus'):
        errors.append('Missing field: fast_quality_w_focus')
    elif not isinstance(config.fast_quality_w_focus, (int, float)):
        errors.append(f'fast_quality_w_focus should be numeric, got {type(config.fast_quality_w_focus)}')
    # Validate fast_quality_w_contrast
    if not hasattr(config, 'fast_quality_w_contrast'):
        errors.append('Missing field: fast_quality_w_contrast')
    elif not isinstance(config.fast_quality_w_contrast, (int, float)):
        errors.append(f'fast_quality_w_contrast should be numeric, got {type(config.fast_quality_w_contrast)}')
    # Validate fast_quality_w_band
    if not hasattr(config, 'fast_quality_w_band'):
        errors.append('Missing field: fast_quality_w_band')
    elif not isinstance(config.fast_quality_w_band, (int, float)):
        errors.append(f'fast_quality_w_band should be numeric, got {type(config.fast_quality_w_band)}')
    # Validate fast_quality_w_bright
    if not hasattr(config, 'fast_quality_w_bright'):
        errors.append('Missing field: fast_quality_w_bright')
    elif not isinstance(config.fast_quality_w_bright, (int, float)):
        errors.append(f'fast_quality_w_bright should be numeric, got {type(config.fast_quality_w_bright)}')
    # Validate fast_quality_w_exposure
    if not hasattr(config, 'fast_quality_w_exposure'):
        errors.append('Missing field: fast_quality_w_exposure')
    elif not isinstance(config.fast_quality_w_exposure, (int, float)):
        errors.append(f'fast_quality_w_exposure should be numeric, got {type(config.fast_quality_w_exposure)}')
    # Validate fast_quality_over_weight
    if not hasattr(config, 'fast_quality_over_weight'):
        errors.append('Missing field: fast_quality_over_weight')
    elif not isinstance(config.fast_quality_over_weight, (int, float)):
        errors.append(f'fast_quality_over_weight should be numeric, got {type(config.fast_quality_over_weight)}')
    # Validate fast_quality_under_weight
    if not hasattr(config, 'fast_quality_under_weight'):
        errors.append('Missing field: fast_quality_under_weight')
    elif not isinstance(config.fast_quality_under_weight, (int, float)):
        errors.append(f'fast_quality_under_weight should be numeric, got {type(config.fast_quality_under_weight)}')
    # Validate buffer_bin_capacity
    if not hasattr(config, 'buffer_bin_capacity'):
        errors.append('Missing field: buffer_bin_capacity')
    elif not isinstance(config.buffer_bin_capacity, int):
        errors.append(f'buffer_bin_capacity should be int, got {type(config.buffer_bin_capacity)}')
    # Validate buffer_bootstrap_k_insertions
    if not hasattr(config, 'buffer_bootstrap_k_insertions'):
        errors.append('Missing field: buffer_bootstrap_k_insertions')
    elif not isinstance(config.buffer_bootstrap_k_insertions, int):
        errors.append(f'buffer_bootstrap_k_insertions should be int, got {type(config.buffer_bootstrap_k_insertions)}')
    # Validate buffer_min_quality
    if not hasattr(config, 'buffer_min_quality'):
        errors.append('Missing field: buffer_min_quality')
    elif not isinstance(config.buffer_min_quality, (int, float)):
        errors.append(f'buffer_min_quality should be numeric, got {type(config.buffer_min_quality)}')
    # Validate buffer_bootstrap_discount
    if not hasattr(config, 'buffer_bootstrap_discount'):
        errors.append('Missing field: buffer_bootstrap_discount')
    elif not isinstance(config.buffer_bootstrap_discount, (int, float)):
        errors.append(f'buffer_bootstrap_discount should be numeric, got {type(config.buffer_bootstrap_discount)}')
    # Validate buffer_similarity_threshold
    if not hasattr(config, 'buffer_similarity_threshold'):
        errors.append('Missing field: buffer_similarity_threshold')
    elif not isinstance(config.buffer_similarity_threshold, (int, float)):
        errors.append(f'buffer_similarity_threshold should be numeric, got {type(config.buffer_similarity_threshold)}')
    # Validate buffer_novelty_weight_pixel
    if not hasattr(config, 'buffer_novelty_weight_pixel'):
        errors.append('Missing field: buffer_novelty_weight_pixel')
    elif not isinstance(config.buffer_novelty_weight_pixel, (int, float)):
        errors.append(f'buffer_novelty_weight_pixel should be numeric, got {type(config.buffer_novelty_weight_pixel)}')
    # Validate buffer_novelty_weight_feature
    if not hasattr(config, 'buffer_novelty_weight_feature'):
        errors.append('Missing field: buffer_novelty_weight_feature')
    elif not isinstance(config.buffer_novelty_weight_feature, (int, float)):
        errors.append(f'buffer_novelty_weight_feature should be numeric, got {type(config.buffer_novelty_weight_feature)}')
    # Validate buffer_quality_margin_similar
    if not hasattr(config, 'buffer_quality_margin_similar'):
        errors.append('Missing field: buffer_quality_margin_similar')
    elif not isinstance(config.buffer_quality_margin_similar, (int, float)):
        errors.append(f'buffer_quality_margin_similar should be numeric, got {type(config.buffer_quality_margin_similar)}')
    # Validate buffer_quality_margin_worst
    if not hasattr(config, 'buffer_quality_margin_worst'):
        errors.append('Missing field: buffer_quality_margin_worst')
    elif not isinstance(config.buffer_quality_margin_worst, (int, float)):
        errors.append(f'buffer_quality_margin_worst should be numeric, got {type(config.buffer_quality_margin_worst)}')
    # Validate buffer_band_edge_min
    if not hasattr(config, 'buffer_band_edge_min'):
        errors.append('Missing field: buffer_band_edge_min')
    elif not isinstance(config.buffer_band_edge_min, (int, float)):
        errors.append(f'buffer_band_edge_min should be numeric, got {type(config.buffer_band_edge_min)}')
    # Validate pipeline_frame_budget_ms
    if not hasattr(config, 'pipeline_frame_budget_ms'):
        errors.append('Missing field: pipeline_frame_budget_ms')
    elif not isinstance(config.pipeline_frame_budget_ms, (int, float)):
        errors.append(f'pipeline_frame_budget_ms should be numeric, got {type(config.pipeline_frame_budget_ms)}')
    # Validate pipeline_skip_on_no_detections
    if not hasattr(config, 'pipeline_skip_on_no_detections'):
        errors.append('Missing field: pipeline_skip_on_no_detections')
    # Validate pipeline_skip_on_no_confirmed
    if not hasattr(config, 'pipeline_skip_on_no_confirmed'):
        errors.append('Missing field: pipeline_skip_on_no_confirmed')
    # Validate pipeline_logging_mode
    if not hasattr(config, 'pipeline_logging_mode'):
        errors.append('Missing field: pipeline_logging_mode')
    # Validate logging_queue_size
    if not hasattr(config, 'logging_queue_size'):
        errors.append('Missing field: logging_queue_size')
    elif not isinstance(config.logging_queue_size, int):
        errors.append(f'logging_queue_size should be int, got {type(config.logging_queue_size)}')
    # Validate pipeline_percentile_window_frames
    if not hasattr(config, 'pipeline_percentile_window_frames'):
        errors.append('Missing field: pipeline_percentile_window_frames')
    elif not isinstance(config.pipeline_percentile_window_frames, int):
        errors.append(f'pipeline_percentile_window_frames should be int, got {type(config.pipeline_percentile_window_frames)}')
    # Validate production_log_path
    if not hasattr(config, 'production_log_path'):
        errors.append('Missing field: production_log_path')
    # Validate debug_log_path
    if not hasattr(config, 'debug_log_path'):
        errors.append('Missing field: debug_log_path')
    # Validate tuning_log_path
    if not hasattr(config, 'tuning_log_path'):
        errors.append('Missing field: tuning_log_path')
    # Validate production_stats_interval_frames
    if not hasattr(config, 'production_stats_interval_frames'):
        errors.append('Missing field: production_stats_interval_frames')
    elif not isinstance(config.production_stats_interval_frames, int):
        errors.append(f'production_stats_interval_frames should be int, got {type(config.production_stats_interval_frames)}')
    # Validate production_frame_interval
    if not hasattr(config, 'production_frame_interval'):
        errors.append('Missing field: production_frame_interval')
    elif not isinstance(config.production_frame_interval, int):
        errors.append(f'production_frame_interval should be int, got {type(config.production_frame_interval)}')
    # Validate debug_frame_interval
    if not hasattr(config, 'debug_frame_interval'):
        errors.append('Missing field: debug_frame_interval')
    elif not isinstance(config.debug_frame_interval, int):
        errors.append(f'debug_frame_interval should be int, got {type(config.debug_frame_interval)}')
    # Validate debug_stats_interval_frames
    if not hasattr(config, 'debug_stats_interval_frames'):
        errors.append('Missing field: debug_stats_interval_frames')
    elif not isinstance(config.debug_stats_interval_frames, int):
        errors.append(f'debug_stats_interval_frames should be int, got {type(config.debug_stats_interval_frames)}')
    # Validate debug_log_detections
    if not hasattr(config, 'debug_log_detections'):
        errors.append('Missing field: debug_log_detections')
    # Validate debug_log_tracks
    if not hasattr(config, 'debug_log_tracks'):
        errors.append('Missing field: debug_log_tracks')
    # Validate debug_log_quality
    if not hasattr(config, 'debug_log_quality'):
        errors.append('Missing field: debug_log_quality')
    # Validate tuning_frame_interval
    if not hasattr(config, 'tuning_frame_interval'):
        errors.append('Missing field: tuning_frame_interval')
    elif not isinstance(config.tuning_frame_interval, int):
        errors.append(f'tuning_frame_interval should be int, got {type(config.tuning_frame_interval)}')
    # Validate tuning_stats_interval_frames
    if not hasattr(config, 'tuning_stats_interval_frames'):
        errors.append('Missing field: tuning_stats_interval_frames')
    elif not isinstance(config.tuning_stats_interval_frames, int):
        errors.append(f'tuning_stats_interval_frames should be int, got {type(config.tuning_stats_interval_frames)}')

    if errors:
        print('VALIDATION FAILED:')
        for e in errors:
            print(f'  - {e}')
        return False
    print(f'All {len(fields)} fields validated successfully.')
    return True

if __name__ == '__main__':
    validate()