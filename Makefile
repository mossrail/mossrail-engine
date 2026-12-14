CXX ?= g++
PYTHON ?= python3
GODOT ?= godot
BUILD_DIR ?= build
CPPFLAGS += -I. -isystem third_party
CXXFLAGS ?= -O2 -DNDEBUG
override CXXFLAGS += -std=c++20 -Wall -Wextra -Wpedantic -MMD -MP
LDFLAGS += -static
LDLIBS += -lz

sources := $(wildcard core/*.cpp graphics/*.cpp audio/*.cpp physics/*.cpp navigation/*.cpp parsers/*.cpp templates/*.cpp cli/*.cpp author/*.cpp game/*.cpp)
objects := $(sources:%.cpp=$(BUILD_DIR)/%.o)
.PHONY: test-art-workflow test-lighting-bake test-animation3d-flow test-ecs-flows test-particle-vfx test-fantasy-arena test-runtime-profiler test-gameplay-simulation test-material-shaders test-character-controller test-asset-pipeline test-balance-lab test-agent-api test-spatial-audio test-anchored-world test-world-navigation test-rigid-extensions test-cli-operations test-camera-director test-versioned-save test-portable-narrative test-portable-playtest test-animation-2d test-gameplay-framework test-portable-localization test-portable-accessibility test-agent-cinematic test-agent-visual-profiles test-agent-npc-sim test-agent-feedback test-editor-feedback-ui test-agent-diagnostics test-agent-cycle test-agent-procedural test-agent-monitor test-agent-gameplay-validation test-agent-level-blockout test-agent-art-direction test-agent-design test-agent-metrics test-agent-import-consumers test-editor-scene-import-inert test-agent-signed-refs test-editor-import-boundary test-editor-collab-merge test-editor-collab-live test-editor-approval-review test-editor-collab-handoff test-agent-safety test-agent-semantic test-agent-context test-agent-docs test-editor-scene-authoring all clean test test-parity test-tools test-visual-quality test-editor-workbench
all: $(BUILD_DIR)/engine
$(BUILD_DIR)/engine: $(objects)
	$(CXX) $(LDFLAGS) -o $@ $^ $(LDLIBS)
$(BUILD_DIR)/%.o: %.cpp
	@mkdir -p $(@D)
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -c $< -o $@
$(BUILD_DIR)/runtime_ecs_test: tests/runtime_ecs.cpp core/runtime_ecs.hpp core/ecs_entity.hpp
	@mkdir -p $(@D)
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -o $@ $<
test: $(BUILD_DIR)/engine $(BUILD_DIR)/runtime_ecs_test
	$(BUILD_DIR)/runtime_ecs_test
	$(PYTHON) tests/legacy.py $(BUILD_DIR)/engine
	$(PYTHON) tests/authoring.py $(BUILD_DIR)/engine
	$(PYTHON) tests/production.py $(BUILD_DIR)/engine
	$(PYTHON) tests/studio.py $(BUILD_DIR)/engine
	$(PYTHON) tests/workshop.py $(BUILD_DIR)/engine
	$(PYTHON) tests/oficina.py $(BUILD_DIR)/engine
	$(PYTHON) tests/space3d.py $(BUILD_DIR)/engine
	$(PYTHON) tests/navigation.py $(BUILD_DIR)/engine
	$(PYTHON) tests/timeline.py $(BUILD_DIR)/engine
	$(PYTHON) tests/pose3d.py $(BUILD_DIR)/engine
	$(PYTHON) tests/skin3d.py $(BUILD_DIR)/engine
	$(PYTHON) tests/scene_hierarchy.py $(BUILD_DIR)/engine
	$(PYTHON) tests/scene_graph.py $(BUILD_DIR)/engine
	$(PYTHON) tests/spec_ecs.py $(BUILD_DIR)/engine
	$(PYTHON) tests/ecs_runtime.py $(BUILD_DIR)/engine
	$(PYTHON) tests/native_checkpoints.py $(BUILD_DIR)/engine
	$(PYTHON) tests/native_project_manifest.py $(BUILD_DIR)/engine
	$(PYTHON) tests/runtime_scene_colliders.py $(BUILD_DIR)/engine
	$(PYTHON) tests/runtime_scene_volumes.py $(BUILD_DIR)/engine
	$(PYTHON) tests/runtime_scene_effects.py $(BUILD_DIR)/engine
	$(PYTHON) tests/gameplay_check.py $(BUILD_DIR)/engine
	$(PYTHON) tests/replay_compare.py $(BUILD_DIR)/engine
	$(PYTHON) tests/playtest_metrics.py $(BUILD_DIR)/engine
	$(PYTHON) tests/loot_balance.py $(BUILD_DIR)/engine
	$(PYTHON) tests/native_benchmark.py $(BUILD_DIR)/engine
	$(PYTHON) tests/visual_probe.py $(BUILD_DIR)/engine
	$(PYTHON) tests/scene_visual.py $(BUILD_DIR)/engine
	$(PYTHON) tests/runtime_stack.py $(BUILD_DIR)/engine
	$(PYTHON) tests/physics_query.py $(BUILD_DIR)/engine
	$(PYTHON) tests/rigid2d.py $(BUILD_DIR)/engine
	$(PYTHON) tests/rigid_shape2d.py $(BUILD_DIR)/engine
	$(PYTHON) tests/rigid_shape2d_sweep.py $(BUILD_DIR)/engine
	$(PYTHON) tests/rigid2d_broadphase.py $(BUILD_DIR)/engine
	$(PYTHON) tests/gltf_import.py $(BUILD_DIR)/engine
	$(PYTHON) tests/gltf_texture.py $(BUILD_DIR)/engine
	$(PYTHON) tests/export_scene.py $(BUILD_DIR)/engine
	$(PYTHON) tests/export_game.py
	$(PYTHON) tests/migration.py
test-parity: $(BUILD_DIR)/engine
	GODOT="$(GODOT)" $(PYTHON) tests/navigation.py $(BUILD_DIR)/engine --godot
	GODOT="$(GODOT)" $(PYTHON) tests/physics_query_godot.py $(BUILD_DIR)/engine "$(GODOT)"
	GODOT="$(GODOT)" $(PYTHON) tests/runtime_stack.py $(BUILD_DIR)/engine --godot
	GODOT="$(GODOT)" $(PYTHON) tests/pose3d_godot.py $(BUILD_DIR)/engine
$(BUILD_DIR)/visual_graph_test: tests/visual_graph_driver.cpp $(BUILD_DIR)/game/visual_graph.o
	@mkdir -p $(@D)
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -o $@ $^
test-tools: $(BUILD_DIR)/engine $(BUILD_DIR)/visual_graph_test
	$(PYTHON) tests/test_visual_graph_native.py $(BUILD_DIR)/visual_graph_test --engine $(BUILD_DIR)/engine
	$(PYTHON) tests/test_native_visual_graph_integration.py $(BUILD_DIR)/engine
	$(PYTHON) tests/replay_capsule.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_replay_workflow.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_replay_time_travel.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_replay_share.py $(BUILD_DIR)/engine
	$(PYTHON) tests/replay_crash.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_level_mission.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_release_readiness.py
	$(PYTHON) tests/test_mossrail_production_model.py
	$(PYTHON) tests/test_mossrail_production_trace.py
	$(PYTHON) tests/test_mossrail_production_exchange.py
	$(PYTHON) tests/test_mossrail_production.py
	$(PYTHON) tests/perf_budget.py
	$(PYTHON) tests/mossrail_agent.py $(BUILD_DIR)/engine
	$(PYTHON) tests/mossrail_scene_audit.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_agent_workflow.py $(BUILD_DIR)/engine
	$(PYTHON) tests/mossrail_npc_surface.py
	$(PYTHON) tests/game_goap.py
	$(PYTHON) tests/combat_rules_test.py
	$(PYTHON) tests/test_mossrail_acceptance_evidence.py
	$(PYTHON) tests/scene_physics_preview.py $(BUILD_DIR)/engine
	$(PYTHON) tests/requirements_ledger.py
	$(PYTHON) tests/test_engine_layout.py --source-release
	$(PYTHON) tests/test_engine_layout_cli.py
	$(PYTHON) tests/asset_inventory.py
	$(PYTHON) tests/scene_dependencies.py
	$(PYTHON) tests/scene_bundle.py
	$(PYTHON) tests/scene_bundle_verify.py
	node tests/game_systems.cjs
	node tests/localization.cjs
	$(PYTHON) tests/localization_cli.py $(BUILD_DIR)/engine
	$(PYTHON) tests/localization_native.py
	node tests/game_inventory.cjs
	node tests/quest_runtime.cjs
	node tests/gameplay_quest_inventory.cjs
	$(PYTHON) tests/test_mossrail_project_index.py
	$(PYTHON) tests/test_mossrail_linked_prefabs.py $(BUILD_DIR)/engine --dispatcher
	$(PYTHON) tests/test_mossrail_terrain3d.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_project_kit.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_visual_script.py
	node tests/test_mossrail_visual_script_runtime.cjs
	node tests/test_mossrail_portable_gameplay.cjs
	$(PYTHON) tests/test_mossrail_art_check.py
	$(PYTHON) tests/test_mossrail_level_check.py $(BUILD_DIR)/engine
	$(PYTHON) tests/source_release.py
	node tests/editor_math.cjs $(BUILD_DIR)/engine
test-visual-quality: $(BUILD_DIR)/engine
	$(PYTHON) tests/test_visual_quality_workflow.py --engine $(BUILD_DIR)/engine --web-build "$(PORTABLE_BUILD)"
test-editor-workbench: $(BUILD_DIR)/engine
	$(PYTHON) tests/test_editor_workbench.py --engine $(BUILD_DIR)/engine --web-build "$(PORTABLE_BUILD)"
test-editor-scene-authoring: $(BUILD_DIR)/engine
	$(PYTHON) tests/test_editor_scene_authoring.py --engine $(BUILD_DIR)/engine
test-editor-collab-handoff: $(BUILD_DIR)/engine
	$(PYTHON) tools/embed_editor_workbench.py --check
	node tests/test_editor_collab_handoff.cjs $(BUILD_DIR)/engine
test-editor-approval-review: $(BUILD_DIR)/engine
	$(PYTHON) tools/embed_editor_workbench.py --check
	MOSSRAIL_APPROVAL_REQUIRE_BACKEND=1 node tests/test_editor_approval_review.cjs $(BUILD_DIR)/engine
test-editor-collab-live: $(BUILD_DIR)/engine
	$(PYTHON) tools/embed_editor_workbench.py --check
	node tests/test_editor_collab_live.cjs $(BUILD_DIR)/engine
test-editor-collab-merge: $(BUILD_DIR)/engine
	$(PYTHON) tools/embed_editor_workbench.py --check
	node tests/test_editor_collab_merge.cjs
test-editor-import-boundary:
	$(PYTHON) tools/embed_editor_workbench.py --check
	node tests/test_editor_import_boundary.cjs "$(PORTABLE_BUILD)"
test-agent-docs: $(BUILD_DIR)/engine
	$(PYTHON) tools/mossrail_agent_reference.py --engine $(BUILD_DIR)/engine --check
	$(PYTHON) tests/test_mossrail_agent_reference.py
	$(PYTHON) tests/test_mossrail_docs_index.py
	$(PYTHON) tests/test_mossrail_interface_catalog.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_agent_operations_catalog.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_agent_recipes.py $(BUILD_DIR)/engine
test-agent-context: $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_context_workflow.py
	$(PYTHON) tests/test_mossrail_context_gather.py
	$(PYTHON) tests/test_mossrail_compact_query.py $(BUILD_DIR)/engine --require-cli
	$(PYTHON) tests/test_mossrail_context_delta.py $(BUILD_DIR)/engine --dispatcher
	$(PYTHON) tests/test_mossrail_index_cache.py
	$(PYTHON) tests/test_mossrail_project_index.py
	$(PYTHON) tests/test_mossrail_efficiency_bench.py
test-agent-safety: $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_access_policy.py
	$(PYTHON) tests/test_mossrail_managed_session.py
	$(PYTHON) tests/test_mossrail_managed_approvals.py
	$(PYTHON) tests/test_mossrail_approval_inbox.py
	$(PYTHON) tests/test_mossrail_approval_retention.py
	$(PYTHON) tests/test_mossrail_approval_epoch.py
	$(PYTHON) tests/test_mossrail_approval_operator.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_collab_live_auth.py
	$(PYTHON) tests/test_mossrail_collab_live.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_bounded_engine.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_bounded_preview.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_managed_native.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_managed_budget.py
	$(PYTHON) tests/test_mossrail_managed_budget_cli.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_native_slots_cli.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_collab_handoff.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_collab_git.py
	$(PYTHON) tests/test_mossrail_collab_git_branch.py
	$(PYTHON) tests/test_mossrail_collab_ancestry.py
	$(PYTHON) tests/test_mossrail_collab_refs.py
	$(PYTHON) tests/test_mossrail_collab_branch_cli.py
	$(PYTHON) tests/test_mossrail_collab_merge.py
	$(PYTHON) tests/test_mossrail_collab_merge_resolution.py
	$(PYTHON) tests/test_mossrail_collab_tree_inventory.py
	$(PYTHON) tests/test_mossrail_collab_merge_full.py
	$(PYTHON) tests/test_mossrail_collab_merge_promote.py
	$(PYTHON) tests/test_mossrail_collab_ref_authority.py
	$(PYTHON) tests/test_mossrail_collab_ref_journal.py
	$(PYTHON) tests/test_mossrail_collab_journal_cli.py
	$(PYTHON) tests/test_mossrail_collab_journal_recovery.py
	$(PYTHON) tests/test_mossrail_collab_rollback_cli.py
	$(PYTHON) tests/test_mossrail_collab_rollback_recovery.py
	$(PYTHON) tests/test_mossrail_collab_rollback_interrupt.py
	$(PYTHON) tests/test_mossrail_import_boundary.py
	$(PYTHON) tests/test_mossrail_typed_import_boundary.py
	$(PYTHON) tests/test_mossrail_import_surfaces.py
test-art-workflow:
	$(PYTHON) tests/test_mossrail_art_ora.py
	$(PYTHON) tests/test_mossrail_art_workflow.py
	$(PYTHON) tests/test_mossrail_art_check.py

test-lighting-bake:
	$(PYTHON) tests/test_mossrail_light_direct.py
	$(PYTHON) tests/test_mossrail_lighting.py

test-animation3d-flow: $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_anim3d.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_anim3d_native.py
	$(PYTHON) tests/pose3d.py $(BUILD_DIR)/engine
	$(PYTHON) tests/skin3d.py $(BUILD_DIR)/engine

test-ecs-flows: $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_ecs_delta.py
	$(PYTHON) tests/test_mossrail_ecs_flow.py $(BUILD_DIR)/engine
	$(PYTHON) tests/spec_ecs.py $(BUILD_DIR)/engine
	$(PYTHON) tests/ecs_runtime.py $(BUILD_DIR)/engine

test-particle-vfx:
	$(PYTHON) tests/test_mossrail_vfx_collision.py
	$(PYTHON) tests/test_mossrail_vfx.py

test-fantasy-arena:
	$(PYTHON) tests/test_mossrail_arena_rules.py
	$(PYTHON) tests/test_mossrail_arena.py
	$(PYTHON) tests/test_mossrail_arena_audio.py
	$(PYTHON) tests/combat_rules_test.py

test-runtime-profiler: $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_profiler.py $(BUILD_DIR)/engine
	$(PYTHON) tests/perf_budget.py

test-gameplay-simulation: $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_sim_network.py
	$(PYTHON) tests/test_mossrail_sim_devices.py
	$(PYTHON) tests/test_mossrail_sim_gameplay.py $(BUILD_DIR)/engine

test-material-shaders:
	EGL_PLATFORM=surfaceless LIBGL_ALWAYS_SOFTWARE=1 LP_NUM_THREADS=2 $(PYTHON) tests/test_mossrail_shader_compute.py
	$(PYTHON) tests/test_mossrail_shader_session.py
	$(PYTHON) tests/test_mossrail_shader_quality.py
	$(PYTHON) tests/test_mossrail_material_shader.py

test-character-controller:
	$(PYTHON) tests/test_mossrail_controller_world.py
	$(PYTHON) tests/test_mossrail_controller.py
	$(PYTHON) tests/test_controller_authored_courses.py

test-asset-pipeline:
	$(PYTHON) tests/test_mossrail_asset_cache.py
	$(PYTHON) tests/test_mossrail_asset_data_models.py
	$(PYTHON) tests/test_mossrail_asset_media_image.py
	$(PYTHON) tests/test_mossrail_asset_build.py
	$(PYTHON) tests/asset_inventory.py
	$(PYTHON) tests/scene_bundle.py
	$(PYTHON) tests/scene_bundle_verify.py

test-balance-lab: $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_balance_progress_loot.py
	$(PYTHON) tests/test_mossrail_balance_market.py
	$(PYTHON) tests/test_mossrail_balance_battle.py
	$(PYTHON) tests/test_mossrail_balance_lab.py
	$(PYTHON) tests/loot_balance.py $(BUILD_DIR)/engine

test-agent-api: $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_agent_api.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_agent_events.py

test-spatial-audio: $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_audio_automation.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_audio_stage.py
	$(PYTHON) tests/test_mossrail_audio_spatial.py
	$(PYTHON) tests/test_mossrail_audio_dsp.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_audio_mix.py $(BUILD_DIR)/engine
	$(PYTHON) tests/workshop.py $(BUILD_DIR)/engine
test-anchored-world: $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_anchored_store.py
	$(PYTHON) tests/test_mossrail_anchored_math.py
	$(PYTHON) tests/test_mossrail_anchored_projection.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_anchored_state.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_anchored_world.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_linked_prefabs.py $(BUILD_DIR)/engine --dispatcher
	$(PYTHON) tests/space3d.py $(BUILD_DIR)/engine
test-world-navigation: $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_nav_tiles.py
	$(PYTHON) tests/test_mossrail_nav_mesh.py
	$(PYTHON) tests/test_mossrail_nav_router.py
	$(PYTHON) tests/test_mossrail_nav_crowd.py
	$(PYTHON) tests/test_mossrail_nav_locate.py
	$(PYTHON) tests/test_mossrail_navigation_world.py
	$(PYTHON) tests/navigation.py $(BUILD_DIR)/engine
test-rigid-extensions: $(BUILD_DIR)/engine
	@set -e; t=$$(mktemp -d); trap 'rm -rf "$$t"' EXIT; \
	  $(CXX) $(CPPFLAGS) -std=c++20 tests/test_rigid_shape2d_extended.cpp $(BUILD_DIR)/physics/rigid_shape2d_extended.o -o "$$t/test"; "$$t/test"
	$(PYTHON) tests/test_mossrail_rigid_extensions.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_rigid_shape_debug.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_physics2d_core.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_shape_cast.py $(BUILD_DIR)/engine
	$(PYTHON) tests/rigid2d.py $(BUILD_DIR)/engine
	$(PYTHON) tests/rigid_shape2d.py $(BUILD_DIR)/engine
	$(PYTHON) tests/rigid_shape2d_sweep.py $(BUILD_DIR)/engine
	$(PYTHON) tests/physics_query.py $(BUILD_DIR)/engine
	$(PYTHON) tests/runtime_scene_colliders.py $(BUILD_DIR)/engine
test-cli-operations: $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_cli_tools.py
	$(PYTHON) tests/test_mossrail_cli_batch.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_cli_completion.py
	$(PYTHON) tests/test_mossrail_cli_output.py
	$(PYTHON) tests/test_mossrail_cli_surface.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_cli_concepts.py
test-camera-director: $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_camera_geometry.py
	$(PYTHON) tests/test_mossrail_camera_composite.py
	$(PYTHON) tests/test_mossrail_camera_director_model.py
	$(PYTHON) tests/test_mossrail_camera_director.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_space3d_camera_view.py
	$(PYTHON) tests/space3d.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_cinematic_camera.py $(BUILD_DIR)/engine
test-versioned-save: $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_save_model.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_save_store.py
	$(PYTHON) tests/test_mossrail_save_async.py
	$(PYTHON) tests/test_mossrail_save_server.py
	$(PYTHON) tests/test_mossrail_save_https.py
	$(PYTHON) tests/test_mossrail_save_cli.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_save_service.py $(BUILD_DIR)/engine
	$(PYTHON) tests/native_checkpoints.py $(BUILD_DIR)/engine
test-portable-narrative: $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_package_narrative.py
	$(PYTHON) tests/test_mossrail_narrative_native.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_narrative_detour.py $(BUILD_DIR)/engine
	node tests/test_mossrail_narrative_session.cjs $(BUILD_DIR)/engine
	node tests/quest_runtime.cjs
	node tests/test_mossrail_narrative_player.cjs $(if $(PORTABLE_BUILD),"$(PORTABLE_BUILD)")
test-portable-playtest: $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_package_playtest.py
	$(PYTHON) tests/test_mossrail_playtest_native.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_playtest_cohorts.py
	node tests/test_mossrail_playtest_session.cjs $(BUILD_DIR)/engine
	node tests/test_mossrail_playtest_panel.cjs
	node tests/test_mossrail_playtest_player.cjs $(if $(PORTABLE_BUILD),"$(PORTABLE_BUILD)")
test-animation-2d: $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_animation2d.py $(BUILD_DIR)/engine
	$(PYTHON) tests/timeline.py $(BUILD_DIR)/engine
	@set -e; t=$$(mktemp -d); trap 'rm -rf "$$t"' EXIT; \
	  $(CXX) $(CPPFLAGS) -std=c++20 tests/animation2d_motion_driver.cpp $(BUILD_DIR)/author/animation2d_motion.o -o "$$t/test"; "$$t/test"; \
	  for name in animation2d_retarget test_animation2d_blend; do \
	    $(CXX) $(CPPFLAGS) -std=c++20 "tests/$$name.cpp" $(filter-out $(BUILD_DIR)/cli/main.o,$(objects)) $(LDLIBS) -o "$$t/test"; \
	    "$$t/test"; \
	  done
test-gameplay-framework: $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_gameplay_framework.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_framework_profile.py $(BUILD_DIR)/engine
	@set -e; t=$$(mktemp -d); trap 'rm -rf "$$t"' EXIT; \
	  for pair in framework_rules_driver:rules test_framework_effects:effects framework_progression:progression; do \
	    $(CXX) $(CPPFLAGS) -std=c++20 tests/$${pair%:*}.cpp $(BUILD_DIR)/game/framework_$${pair#*:}.o -o "$$t/test"; \
	    "$$t/test"; \
	  done; \
	  $(CXX) $(CPPFLAGS) -std=c++20 tests/test_mossrail_framework_checkpoint.cpp $(filter-out $(BUILD_DIR)/cli/main.o,$(objects)) $(LDLIBS) -o "$$t/test"; \
	  $(BUILD_DIR)/engine --new "$$t/level" --template platformer; "$$t/test" "$$t/level"
test-portable-localization: $(BUILD_DIR)/engine
	node tests/localization.cjs
	$(PYTHON) tests/localization_cli.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_localization_exchange.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_package_localization.py
	node tests/test_mossrail_localization_live.cjs
	node tests/test_mossrail_localization_media.cjs
	node tests/test_mossrail_localization_player.cjs $(if $(PORTABLE_BUILD),"$(PORTABLE_BUILD)")
test-portable-accessibility: $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_package_accessibility.py
	node --test tests/test_portable_accessibility_prefs.cjs
	node tests/test_mossrail_accessibility_panel.cjs
	node tests/test_mossrail_accessibility_captions.cjs $(BUILD_DIR)/engine
	node tests/test_mossrail_accessibility_browser.cjs $(if $(PORTABLE_BUILD),"$(PORTABLE_BUILD)")
test-agent-cinematic: $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_cinematic_timeline.py
	$(PYTHON) tests/test_mossrail_cinematic_camera.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_cinematic_sound.py
	$(PYTHON) tests/test_mossrail_cinematic_post.py
	$(PYTHON) tests/test_mossrail_cinematic_cli.py $(BUILD_DIR)/engine
test-agent-visual-profiles: $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_visual_profile_graph.py
	$(PYTHON) tests/test_mossrail_visual_profile_scene.py
	$(PYTHON) tests/test_mossrail_visual_profile_effects.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_visual_profile_shader.py
	$(PYTHON) tests/test_mossrail_visual_profile_cli.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_visual_profile_domains.py
test-agent-npc-sim:
	$(PYTHON) tests/test_mossrail_npc_perception.py
	$(PYTHON) tests/test_mossrail_npc_steering.py
	$(PYTHON) tests/test_mossrail_npc_decision.py
	$(PYTHON) tests/test_mossrail_npc_needs.py
	$(PYTHON) tests/test_mossrail_npc_sim_cli.py
	$(PYTHON) tests/test_mossrail_npc_supply_cli.py
test-agent-feedback: $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_feedback_capture.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_feedback_overlay.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_visual_space_debug.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_feedback_lighting.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_feedback_cli.py $(BUILD_DIR)/engine
test-editor-feedback-ui:
	node tests/test_mossrail_feedback_ui.cjs
test-agent-diagnostics: $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_diag_build.py
	$(PYTHON) tests/test_mossrail_diag_stack.py
	$(PYTHON) tests/test_mossrail_diag_native.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_diag_baseline.py
	$(PYTHON) tests/test_mossrail_diagnostics_cli.py $(BUILD_DIR)/engine
test-agent-cycle: $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_cycle_stage.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_cycle_runtime.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_cycle_package.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_cycle_delivery.py
	$(PYTHON) tests/test_mossrail_cycle_cli.py $(BUILD_DIR)/engine
test-agent-procedural: $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_proc_noise.py
	$(PYTHON) tests/test_mossrail_proc_structures.py
	$(PYTHON) tests/test_mossrail_proc_wfc.py
	$(PYTHON) tests/test_mossrail_proc_ecology.py
	$(PYTHON) tests/test_mossrail_proc_family.py
	$(PYTHON) tests/test_mossrail_procedural_cli.py $(BUILD_DIR)/engine
test-agent-monitor: $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_monitor_store.py
	$(PYTHON) tests/test_mossrail_monitor_observations.py
	$(PYTHON) tests/test_mossrail_monitor_reports.py
	$(PYTHON) tests/test_mossrail_monitor_scene.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_monitor_runner.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_monitor_cli.py $(BUILD_DIR)/engine
test-agent-gameplay-validation: $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_gameplay_lifecycle.py
	$(PYTHON) tests/test_mossrail_gameplay_spatial.py
	$(PYTHON) tests/test_mossrail_gameplay_contracts.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_gameplay_save_gate.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_gameplay_validation_cli.py $(BUILD_DIR)/engine
test-agent-level-blockout: $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_level_blockout_grid.py
	$(PYTHON) tests/test_mossrail_level_blockout_features.py
	$(PYTHON) tests/test_mossrail_level_blockout_routes.py
	$(PYTHON) tests/test_mossrail_level_blockout_sim.py
	$(PYTHON) tests/test_mossrail_level_blockout_cli.py $(BUILD_DIR)/engine
test-agent-art-direction: $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_art_direction_compare.py
	$(PYTHON) tests/test_mossrail_art_direction_grade.py
	$(PYTHON) tests/test_mossrail_art_direction_materials.py
	$(PYTHON) tests/test_mossrail_art_direction_motion.py
	$(PYTHON) tests/test_mossrail_art_direction_cli.py
test-agent-design: $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_design_rules.py
	$(PYTHON) tests/test_mossrail_design_combat.py
	$(PYTHON) tests/test_mossrail_design_economy.py
	$(PYTHON) tests/test_mossrail_design_trace.py
	$(PYTHON) tests/test_mossrail_design_cli.py
	$(PYTHON) tests/test_mossrail_design_demo.py $(BUILD_DIR)/engine
test-agent-metrics: $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_metrics_usage.py
	$(PYTHON) tests/test_mossrail_metrics_times.py
	$(PYTHON) tests/test_mossrail_metrics_quality.py
	$(PYTHON) tests/test_mossrail_metrics_cli.py
	$(PYTHON) tests/test_mossrail_metrics_capture.py
test-agent-import-consumers: $(BUILD_DIR)/engine
	$(PYTHON) tests/test_import_context_consumers_boundary.py
	$(PYTHON) tests/test_import_native_png_boundary.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_import_native_gltf_boundary.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_import_native_visual_boundary.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_import_legacy_project_boundary.py $(BUILD_DIR)/engine
	$(PYTHON) tests/test_import_web_visual_script_boundary.py $(if $(PORTABLE_BUILD),--portable-build "$(PORTABLE_BUILD)")
test-editor-scene-import-inert:
	node tests/test_editor_scene_import_inert.cjs
test-agent-signed-refs:
	$(PYTHON) tests/test_collab_ref_signature.py
	$(PYTHON) tests/test_collab_ref_signed_cli.py
	$(PYTHON) tests/test_collab_ref_signed_clock.py
test-agent-semantic: $(BUILD_DIR)/engine
	$(PYTHON) tests/test_mossrail_semantic_sources.py
	$(PYTHON) tests/test_mossrail_semantic_docs.py
	$(PYTHON) tests/test_mossrail_semantic_code.py
	$(PYTHON) tests/test_mossrail_semantic_graph.py
	$(PYTHON) tests/test_mossrail_semantic_workflow.py
clean:
	rm -rf "$(BUILD_DIR)"
ifneq ($(MOSSRAIL_DEPFILE_INCLUDE),0)
-include $(objects:.o=.d)
endif

.PHONY: test-open-world
test-open-world: $(BUILD_DIR)/engine
	python3 tests/test_mossrail_region_state.py
	python3 tests/test_mossrail_open_world.py
	python3 tests/test_mossrail_terrain3d.py $(BUILD_DIR)/engine

.PHONY: test-game-ui
test-game-ui:
	python3 tests/test_mossrail_game_ui_contract.py
	python3 tests/test_mossrail_game_ui.py

.PHONY: test-build-system
test-build-system:
	python3 tests/test_mossrail_build_artifacts.py
	python3 tests/test_mossrail_build_system.py

.PHONY: test-components
test-components: $(BUILD_DIR)/engine
	python3 tests/test_mossrail_components.py $(BUILD_DIR)/engine
	python3 tests/test_mossrail_component_compositions.py
