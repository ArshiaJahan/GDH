using System;
using System.Collections;
using System.Collections.Generic;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.SceneManagement;
using UnityEngine.TestTools;

namespace Harness.Scenario.Tests
{
    /// <summary>
    /// Base class for deterministic PlayMode scenario tests: a fresh empty scene per test, a seeded ScenarioRng,
    /// a per-test ScenarioLog run folder, and time settings that are restored afterwards.
    /// </summary>
    public abstract class ScenarioFixture
    {
        protected uint Seed = 12345;
        protected ScenarioRng Rng;
        protected Scene TestScene;

        readonly List<TimeSettingsScope> scopes = new List<TimeSettingsScope>();

        [UnitySetUp]
        public IEnumerator ScenarioSetUp()
        {
            string testName = TestContext.CurrentContext.Test.Name;
            ScenarioLog.RunId = ScenarioLog.SafeName(testName) + "-" + DateTime.Now.ToString("yyyyMMdd-HHmmss");
            Rng = new ScenarioRng(Seed);
            TestScene = SceneManager.CreateScene("Scenario_" + ScenarioLog.SafeName(testName));
            SceneManager.SetActiveScene(TestScene);
            yield return null;
        }

        [UnityTearDown]
        public IEnumerator ScenarioTearDown()
        {
            for (int i = scopes.Count - 1; i >= 0; i--) scopes[i].Dispose();
            scopes.Clear();
            if (TestScene.IsValid() && TestScene.isLoaded)
            {
                // The active scene cannot be the only loaded scene when unloading; the test runner keeps its own.
                if (SceneManager.GetActiveScene() == TestScene)
                {
                    for (int i = 0; i < SceneManager.sceneCount; i++)
                    {
                        Scene other = SceneManager.GetSceneAt(i);
                        if (other != TestScene && other.isLoaded) { SceneManager.SetActiveScene(other); break; }
                    }
                }
                if (SceneManager.sceneCount > 1) yield return SceneManager.UnloadSceneAsync(TestScene);
            }
        }

        /// <summary>Simulate a frame rate (Time.captureFramerate = fps). Disposed automatically at teardown.</summary>
        protected TimeSettingsScope UseTime(int fps, float fixedDeltaTime = 0f, float timeScale = 1f)
        {
            var scope = new TimeSettingsScope(fps, fixedDeltaTime, timeScale);
            scopes.Add(scope);
            return scope;
        }

        /// <summary>New GameObject in TestScene with the given components.</summary>
        protected GameObject Spawn(string name, params Type[] components)
        {
            var go = new GameObject(name);
            SceneManager.MoveGameObjectToScene(go, TestScene);
            if (components != null)
                foreach (Type t in components) go.AddComponent(t);
            return go;
        }

        /// <summary>Yield WaitForFixedUpdate <paramref name="steps"/> times (physics steps).</summary>
        protected static IEnumerator Fixed(int steps)
        {
            for (int i = 0; i < steps; i++) yield return new WaitForFixedUpdate();
        }

        /// <summary>Yield frames until Time.time has advanced by <paramref name="seconds"/> (simulated seconds).</summary>
        protected static IEnumerator SimSeconds(float seconds)
        {
            float start = Time.time;
            while (Time.time - start < seconds - 1e-4f) yield return null;
        }
    }
}
